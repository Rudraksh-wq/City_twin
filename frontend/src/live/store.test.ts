import { expect, test, vi } from "vitest";

import type { ServerMessage, Snapshot, Tick } from "../contract/types";
import { connect } from "./connection";
import { along, remaining } from "./geometry";
import { LiveStore } from "./store";

const ambulance = { id: "A1", lon: 0, lat: 0, progress: 0, status: "to_incident" };
const impact = {
  wards_losing_access: 0,
  residents_losing_access: 0,
  ambulance_minutes_saved: 0,
  hospitals_kept_below_capacity: 0,
  calls: 0,
  calls_waiting: 0,
  patients_delivered: 0,
  mean_response_minutes: null,
};

const snapshot = {
  scenario: {
    key: "k",
    label: "L",
    caption: "L",
    duration_s: 10,
    hours: [],
    start_hour: 0,
    rain: {},
    what_if_mm_per_hour: 0,
  },
  status: { running: true, speed: 30, finished: false, plan_approved: false, scripted: false },
  time_s: 0,
  clock: "2022-09-04T15:00",
  rain_hour: 0,
  rain_mm: 0,
  hospitals: [],
  ambulances: [{ ...ambulance, destination_id: null }],
  routes: {
    A1: [
      [0, 0],
      [10, 0],
    ],
  },
  flood: [],
  wards: {},
  outlooks: [],
  events: [],
  impact,
  recommendation: null,
  reports: [],
  drafts: null,
  weather: null,
} as unknown as Snapshot;

const message = (type: string, payload: unknown) =>
  ({ v: 1, seq: 1, simTime: "", type, payload }) as ServerMessage;

test("positions follow the route", () => {
  const line: [number, number][] = [
    [0, 0],
    [10, 0],
    [10, 10],
  ];

  expect(along(line, 0.75)).toEqual([10, 5]);
  expect(remaining(line, 0.75)).toEqual([
    [10, 5],
    [10, 10],
  ]);
});

test("ambulances are interpolated between ticks", () => {
  const store = new LiveStore();
  store.apply(message("snapshot", snapshot), 0);
  const tick = {
    ambulances: [{ ...ambulance, lon: 4, progress: 0.4, destination_id: null }],
    routes: {},
    hospitals: [],
    flood: [],
    impact,
  } as unknown as Tick;

  store.apply(message("tick", tick), 1000);

  expect(store.positionOf("A1", 1050)[0]).toBeCloseTo(2);
  expect(store.positionOf("A1", 5000)[0]).toBeCloseTo(4);
});

test("an event already in the snapshot is not listed twice", () => {
  const store = new LiveStore();
  const event = { id: 1, sim_time: "", kind: "demo", severity: "info", message: "m", data: {} };
  store.apply(message("snapshot", { ...snapshot, events: [event] }), 0);

  store.apply(message("event", event), 1);

  expect(store.events).toHaveLength(1);
});

test("the socket reconnects with growing delays and replaces state from a snapshot", () => {
  vi.useFakeTimers();
  const sockets: Fake[] = [];
  class Fake {
    onmessage: ((e: { data: string }) => void) | null = null;
    onclose: (() => void) | null = null;
    constructor() {
      sockets.push(this);
    }
    close() {}
  }
  const store = new LiveStore();
  const stop = connect("ws://test", store, Fake as unknown as typeof WebSocket);

  sockets[0].onclose!();
  expect(store.getView().connection).toBe("offline");
  vi.advanceTimersByTime(500);
  sockets[1].onclose!();
  vi.advanceTimersByTime(500);
  expect(sockets).toHaveLength(2);
  vi.advanceTimersByTime(500);
  sockets[2].onmessage!({ data: JSON.stringify(message("snapshot", snapshot)) });

  expect(store.getView().connection).toBe("live");
  expect(store.getView().ambulances).toHaveLength(1);
  stop();
  vi.useRealTimers();
});
