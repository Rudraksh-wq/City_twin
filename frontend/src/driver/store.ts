/** One ambulance's view, fed by its own socket channel or by real GPS. */
import type { DriverPlan, DriveState, ServerMessage, StaticData } from "../contract/types";
import type { LonLat } from "../live/geometry";
import type { Connection } from "../live/store";

export interface DriverView {
  connection: Connection;
  plan: DriverPlan | null;
  drive: DriveState | null;
}

const TICK_MS = 100;
const PUBLISH_MS = 200;

export class DriverStore {
  connection: Connection = "connecting";
  plan: DriverPlan | null = null;
  drive: DriveState | null = null;
  details: StaticData = { hospitals: [], flood_points: [], flood_roads: {} };
  lastBytes = 0;
  /** True while real GPS supplies the view, so the simulated channel is set aside. */
  live = false;
  /** Bumped when the route, water or hospitals change. */
  version = 0;

  private previous: DriveState | null = null;
  private at = 0;
  private listeners = new Set<() => void>();
  private timer: ReturnType<typeof setTimeout> | null = null;
  private view: DriverView = { connection: "connecting", plan: null, drive: null };

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => void this.listeners.delete(listener);
  };

  getView = () => this.view;

  setDetails(details: StaticData) {
    this.details = details;
  }

  setConnection(connection: Connection) {
    this.connection = connection;
    this.publish(true);
  }

  apply(message: ServerMessage, now: number, bytes = 0) {
    this.lastBytes = bytes;
    if (this.live) return;
    if (message.type === "driver") this.setPlan(message.payload);
    else if (message.type === "drive") this.setDrive(message.payload, now);
  }

  setPlan(plan: DriverPlan) {
    this.plan = plan;
    this.version++;
    this.publish(true);
  }

  setDrive(drive: DriveState, now: number) {
    const turned = drive.next_index !== this.drive?.next_index;
    this.previous = this.drive;
    this.drive = drive;
    this.at = now;
    this.publish(turned); // a new instruction shows at once
  }

  /** Where the ambulance is and which way it faces, between two ticks. */
  pose(now: number): { position: LonLat; heading: number } | null {
    const drive = this.drive;
    if (!drive) return null;
    const from = this.previous ?? drive;
    const share = Math.min((now - this.at) / TICK_MS, 1);
    const turn = ((drive.heading - from.heading + 540) % 360) - 180;
    const jumped = Math.hypot(drive.lon - from.lon, drive.lat - from.lat) > 0.01;
    const mix = (a: number, b: number) => (jumped ? b : a + (b - a) * share);
    return {
      position: [mix(from.lon, drive.lon), mix(from.lat, drive.lat)],
      heading: from.heading + turn * share,
    };
  }

  private publish(immediately: boolean) {
    const send = () => {
      if (this.timer) clearTimeout(this.timer);
      this.timer = null;
      this.view = { connection: this.connection, plan: this.plan, drive: this.drive };
      this.listeners.forEach((listener) => listener());
    };
    if (immediately) send();
    else this.timer ??= setTimeout(send, PUBLISH_MS);
  }
}
