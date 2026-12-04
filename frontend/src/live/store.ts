/**
 * Live twin state kept outside React. The map reads it every frame; panels subscribe and are
 * notified at most a few times a second.
 */
import type {
  Ambulance,
  ChangeRequest,
  Drafts,
  EventItem,
  FloodPoint,
  Hospital,
  Impact,
  Recommendation,
  Report,
  Scenario,
  ServerMessage,
  SimStatus,
  Snapshot,
  StaticData,
  Tick,
  Weather,
} from "../contract/types";
import { along, type LonLat } from "./geometry";

export type Connection = "connecting" | "live" | "offline";

export interface Unit {
  view: Ambulance;
  from: number; // route progress at the previous tick
  moved: boolean; // false when the route changed, so there is nothing to interpolate
  trail: LonLat[];
}

export interface Ghost {
  path: LonLat[];
  at: number;
}

export interface View {
  connection: Connection;
  ready: boolean;
  scenario: Scenario | null;
  status: SimStatus;
  timeS: number;
  clock: string;
  rainHour: number;
  rainMm: number;
  hospitals: Hospital[];
  ambulances: Ambulance[];
  flood: FloodPoint[];
  events: EventItem[];
  impact: Impact | null;
  recommendation: Recommendation | null;
  reports: Report[];
  drafts: Drafts | null;
  weather: Weather | null;
  requests: ChangeRequest[];
  selection: Selection | null;
  picking: string | null;
}

export interface Selection {
  report: string;
  candidate: string | null;
}

const EVENT_LIMIT = 80;
const TRAIL_LENGTH = 24;
export const TICK_MS = 100;
export const GHOST_MS = 3000;
export const PUBLISH_MS = 200;

/** Fixed details plus current state, by id. */
function join<S extends { id: string }, D extends { id: string }>(fixed: S[], now: D[]) {
  const current = new Map(now.map((item) => [item.id, item]));
  return new Map(
    fixed.flatMap((item) => {
      const state = current.get(item.id);
      return state ? [[item.id, { ...item, ...state }] as const] : [];
    }),
  );
}

export class LiveStore {
  connection: Connection = "connecting";
  scenario: Scenario | null = null;
  status: SimStatus = { running: false, speed: 30, finished: false, plan_approved: false, scripted: false };
  timeS = 0;
  clock = "";
  rainHour = 0;
  rainMm = 0;
  hospitals = new Map<string, Hospital>();
  units = new Map<string, Unit>();
  routes = new Map<string, LonLat[]>();
  ghosts: Ghost[] = [];
  flood = new Map<string, FloodPoint>();
  wards: Record<string, number> = {};
  events: EventItem[] = [];
  impact: Impact | null = null;
  recommendation: Recommendation | null = null;
  reports: Report[] = [];
  drafts: Drafts | null = null;
  weather: Weather | null = null;
  requests: ChangeRequest[] = [];
  flooded: LonLat[][] = [];
  selection: Selection | null = null;
  picking: string | null = null; // report waiting for a click on the map
  tickAt = 0;
  details: StaticData = { hospitals: [], flood_points: [], flood_roads: {} };
  lastBytes = 0;
  /** Bumped when the matching map layer needs new colours or shapes. */
  versions = { flood: 0, wards: 0, hospitals: 0 };

  private replaced = new Map<string, LonLat[]>();
  private listeners = new Set<() => void>();
  private timer: ReturnType<typeof setTimeout> | null = null;
  private view: View = this.build();

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => void this.listeners.delete(listener);
  };

  getView = () => this.view;

  setConnection(connection: Connection) {
    this.connection = connection;
    this.publish(true);
  }

  select(report: string, candidate?: string) {
    const first = this.reports.find((r) => r.id === report)?.candidates[0]?.id ?? null;
    this.selection = { report, candidate: candidate ?? first };
    this.publish(true);
  }

  pick(report: string | null) {
    this.picking = report;
    this.publish(true);
  }

  upsert(report: Report) {
    const known = this.reports.some((r) => r.id === report.id);
    this.reports = known
      ? this.reports.map((r) => (r.id === report.id ? report : r))
      : [report, ...this.reports];
    this.publish(true);
  }

  /** What never changes. Must be set before the first snapshot is applied. */
  setDetails(details: StaticData) {
    this.details = details;
  }

  apply(message: ServerMessage, now: number, bytes = 0) {
    this.lastBytes = bytes;
    switch (message.type) {
      case "snapshot":
        this.reset(message.payload, now);
        return this.publish(true);
      case "tick":
        this.tick(message.payload, now);
        return this.publish(false);
      case "event": {
        const event = message.payload;
        // A snapshot may already hold an event that is also sent on its own.
        if (this.events.some((e) => e.id === event.id)) return;
        this.events = [event, ...this.events].slice(0, EVENT_LIMIT);
        const id = event.data["ambulance"];
        const old = typeof id === "string" ? this.replaced.get(id) : undefined;
        if (event.kind === "reroute" && old) this.ghosts.push({ path: old, at: now });
        return this.publish(false);
      }
      case "recommendation":
        this.recommendation = message.payload;
        return this.publish(true);
      case "report":
        return this.upsert(message.payload);
      case "drafts":
        this.drafts = message.payload;
        return this.publish(true);
      case "requests":
        this.requests = message.payload.requests;
        this.flooded = message.payload.flooded as LonLat[][];
        return this.publish(true);
      case "weather":
        this.weather = message.payload;
        return this.publish(true);
      case "ack":
        this.status = message.payload.status;
        if (message.payload.action === "approve") this.recommendation = null;
        return this.publish(true);
    }
  }

  /** Where to draw an ambulance between two ticks. */
  positionOf(id: string, now: number): LonLat {
    const unit = this.units.get(id)!;
    const path = this.routes.get(id);
    if (!unit.moved || !path || path.length < 2) return [unit.view.lon, unit.view.lat];
    const share = Math.min((now - this.tickAt) / TICK_MS, 1);
    return along(path, unit.from + (unit.view.progress - unit.from) * share);
  }

  private reset(snapshot: Snapshot, now: number) {
    this.scenario = snapshot.scenario;
    this.status = snapshot.status;
    this.timeS = snapshot.time_s;
    this.clock = snapshot.clock;
    this.rainHour = snapshot.rain_hour;
    this.rainMm = snapshot.rain_mm;
    this.hospitals = join(this.details.hospitals, snapshot.hospitals);
    this.routes = new Map(Object.entries(snapshot.routes));
    this.units = new Map(
      snapshot.ambulances.map((a) => [
        a.id,
        { view: a, from: a.progress, moved: false, trail: [] },
      ]),
    );
    this.flood = join(this.details.flood_points, snapshot.flood);
    this.wards = snapshot.wards;
    this.events = [...snapshot.events].reverse();
    this.impact = snapshot.impact;
    this.recommendation = snapshot.recommendation;
    this.reports = []; // drafts and reports follow as their own messages
    this.drafts = null;
    this.weather = snapshot.weather;
    this.requests = snapshot.requests ?? [];
    this.flooded = (snapshot.flooded ?? []) as LonLat[][];
    if (!this.reports.some((r) => r.id === this.selection?.report)) this.selection = null;
    this.picking = null;
    this.ghosts = [];
    this.replaced.clear();
    this.tickAt = now;
    this.versions = {
      flood: this.versions.flood + 1,
      wards: this.versions.wards + 1,
      hospitals: this.versions.hospitals + 1,
    };
  }

  private tick(tick: Tick, now: number) {
    this.timeS = tick.time_s;
    this.clock = tick.clock;
    this.rainHour = tick.rain_hour;
    this.rainMm = tick.rain_mm;
    this.impact = tick.impact;
    this.tickAt = now;
    const rerouted = new Set(Object.keys(tick.routes));
    for (const [id, path] of Object.entries(tick.routes)) {
      const old = this.routes.get(id);
      if (old?.length) this.replaced.set(id, old);
      this.routes.set(id, path);
    }
    for (const view of tick.ambulances) {
      const unit = this.units.get(view.id);
      const moving =
        unit !== undefined && (unit.view.lon !== view.lon || unit.view.lat !== view.lat);
      const trail = moving ? [...unit.trail, [unit.view.lon, unit.view.lat] as LonLat] : [];
      this.units.set(view.id, {
        view,
        from: unit?.view.progress ?? view.progress,
        moved: moving && !rerouted.has(view.id),
        trail: trail.slice(-TRAIL_LENGTH),
      });
    }
    for (const change of tick.hospitals) {
      const hospital = this.hospitals.get(change.id);
      if (hospital) this.hospitals.set(change.id, { ...hospital, ...change });
    }
    if (tick.hospitals.length) this.versions.hospitals++;
    for (const change of tick.flood) {
      const point = this.flood.get(change.id);
      if (point) this.flood.set(change.id, { ...point, ...change });
    }
    if (tick.flood.length) this.versions.flood++;
    if (tick.wards) {
      this.wards = tick.wards;
      this.versions.wards++;
    }
    this.ghosts = this.ghosts.filter((g) => now - g.at < GHOST_MS);
  }

  private build(): View {
    return {
      connection: this.connection,
      ready: this.scenario !== null,
      scenario: this.scenario,
      status: this.status,
      timeS: this.timeS,
      clock: this.clock,
      rainHour: this.rainHour,
      rainMm: this.rainMm,
      hospitals: [...this.hospitals.values()],
      ambulances: [...this.units.values()].map((u) => u.view),
      flood: [...this.flood.values()],
      events: this.events,
      impact: this.impact,
      recommendation: this.recommendation,
      reports: this.reports,
      drafts: this.drafts,
      weather: this.weather,
      requests: this.requests,
      selection: this.selection,
      picking: this.picking,
    };
  }

  private publish(immediately: boolean) {
    const send = () => {
      if (this.timer) clearTimeout(this.timer);
      this.timer = null;
      this.view = this.build();
      this.listeners.forEach((listener) => listener());
    };
    if (immediately) send();
    else this.timer ??= setTimeout(send, PUBLISH_MS);
  }
}
