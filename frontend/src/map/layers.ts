import type { Layer } from "@deck.gl/core";
import { GeoJsonLayer, PathLayer, ScatterplotLayer, TextLayer } from "@deck.gl/layers";
import type { FeatureCollection } from "geojson";

import type { Candidate, FloodPoint, Hospital, Report } from "../contract/types";
import { remaining, type LonLat } from "../live/geometry";
import { GHOST_MS, type Ghost, type LiveStore, type Unit } from "../live/store";
import { occupancy, occupancyLevel } from "../panels/format";
import type { Palette } from "./palette";

export interface RoadLine {
  major: boolean;
  path: LonLat[];
}

export interface Backdrop {
  wards: FeatureCollection | null;
  roads: RoadLine[] | null; // only set when drawing the offline basemap
}

interface Closure {
  path: LonLat[];
  closed: boolean;
}

const cache = {
  version: -1,
  roads: null as LiveStore["details"]["flood_roads"] | null,
  closures: [] as Closure[],
  points: [] as FloodPoint[],
};

function flooding(store: LiveStore) {
  const roads = store.details.flood_roads;
  if (cache.version !== store.versions.flood || cache.roads !== roads) {
    cache.version = store.versions.flood;
    cache.roads = roads;
    cache.points = [...store.flood.values()].filter((p) => p.status !== "normal");
    cache.closures = cache.points
      .filter((p) => p.status !== "watch")
      .flatMap((p) =>
        (roads[p.id] ?? []).map((path) => ({ path, closed: p.status === "closed" })),
      );
  }
  return cache;
}

const siren = (unit: Unit) =>
  unit.view.status === "to_incident" || unit.view.status === "to_hospital";

export function buildLayers(
  store: LiveStore,
  backdrop: Backdrop,
  colours: Palette,
  now: number,
): Layer[] {
  const { closures, points } = flooding(store);
  const pulse = (Math.sin(now / 220) + 1) / 2;
  const units = [...store.units.values()];
  const places = new Map(units.map((u) => [u.view.id, store.positionOf(u.view.id, now)]));
  const hospitals = [...store.hospitals.values()];
  const layers: Layer[] = [];

  if (backdrop.roads) {
    layers.push(
      new PathLayer<RoadLine>({
        id: "offline-roads",
        data: backdrop.roads,
        getPath: (d) => d.path,
        getColor: colours.road,
        getWidth: (d) => (d.major ? 2.5 : 1),
        widthUnits: "pixels",
      }),
    );
  }
  if (backdrop.wards) {
    layers.push(
      new GeoJsonLayer({
        id: "wards",
        data: backdrop.wards,
        stroked: true,
        filled: true,
        getFillColor: (f) => [...colours.critical, store.wards[String(f.id)] ? 48 : 0],
        getLineColor: [...colours.secondary, 70],
        getLineWidth: 1,
        lineWidthUnits: "pixels",
        updateTriggers: { getFillColor: store.versions.wards },
      }),
    );
  }

  layers.push(
    new PathLayer<Closure>({
      id: "flooded-roads",
      data: closures,
      getPath: (d) => d.path,
      getColor: (d) => [...colours.water, d.closed ? 255 : 110],
      getWidth: (d) => (d.closed ? 5 : 3),
      widthUnits: "pixels",
      capRounded: true,
    }),
    new ScatterplotLayer<FloodPoint>({
      id: "flood-points",
      data: points,
      getPosition: (d) => [d.lon, d.lat],
      radiusUnits: "pixels",
      getRadius: (d) => (d.status === "closed" ? 4 : 3),
      getFillColor: (d) => (d.status === "watch" ? colours.warning : colours.water),
      pickable: true,
    }),
    new ScatterplotLayer<FloodPoint>({
      id: "flood-pulse",
      data: points.filter((p) => p.status === "closed"),
      getPosition: (d) => [d.lon, d.lat],
      radiusUnits: "pixels",
      stroked: true,
      filled: false,
      getRadius: 5 + 6 * pulse,
      getLineColor: [...colours.water, Math.round(200 * (1 - pulse))],
      getLineWidth: 1.5,
      lineWidthUnits: "pixels",
      updateTriggers: { getRadius: now, getLineColor: now },
    }),
    new PathLayer<Ghost>({
      id: "replaced-routes",
      data: store.ghosts.filter((g) => now - g.at < GHOST_MS),
      getPath: (g) => g.path,
      getColor: (g) => [
        ...colours.warning,
        Math.round(220 * Math.max(0, 1 - (now - g.at) / GHOST_MS)),
      ],
      getWidth: 3,
      widthUnits: "pixels",
      updateTriggers: { getColor: now },
    }),
    new PathLayer<Unit>({
      id: "routes",
      data: units.filter((u) => u.view.status !== "idle"),
      getPath: (u) => remaining(store.routes.get(u.view.id) ?? [], u.view.progress),
      getColor: (u) => [...colours.ambulance, siren(u) ? 150 : 60],
      getWidth: 2,
      widthUnits: "pixels",
      updateTriggers: { getPath: now },
    }),
    new PathLayer<Unit>({
      id: "trails",
      data: units.filter((u) => u.trail.length > 0),
      getPath: (u) => [...u.trail, places.get(u.view.id)!],
      getColor: (u) => (siren(u) ? [...colours.critical, 200] : [...colours.ambulance, 120]),
      getWidth: 4,
      widthUnits: "pixels",
      capRounded: true,
      jointRounded: true,
      updateTriggers: { getPath: now },
    }),
    new ScatterplotLayer<Hospital>({
      id: "hospitals",
      data: hospitals,
      getPosition: (h) => [h.lon, h.lat],
      radiusUnits: "pixels",
      stroked: true,
      getRadius: (h) => (occupancy(h) > 0.9 ? 9 + 2 * pulse : 9),
      getFillColor: [...colours.bg, 230],
      getLineColor: (h) => colours[occupancyLevel(h)],
      getLineWidth: 3,
      lineWidthUnits: "pixels",
      pickable: true,
      updateTriggers: { getRadius: now, getLineColor: store.versions.hospitals },
    }),
    new TextLayer<Hospital>({
      id: "hospital-marks",
      data: hospitals,
      getPosition: (h) => [h.lon, h.lat],
      getText: () => "H",
      getSize: 11,
      getColor: colours.text,
      fontFamily: "IBM Plex Sans, sans-serif",
      fontWeight: 600,
    }),
    new ScatterplotLayer<Unit>({
      id: "ambulances",
      data: units,
      getPosition: (u) => places.get(u.view.id)!,
      radiusUnits: "pixels",
      stroked: true,
      getRadius: 7,
      getFillColor: colours.ambulance,
      getLineColor: colours.bg,
      getLineWidth: 1.5,
      lineWidthUnits: "pixels",
      pickable: true,
      updateTriggers: { getPosition: now },
    }),
    new ScatterplotLayer<Unit>({
      id: "sirens",
      data: units,
      getPosition: (u) => places.get(u.view.id)!,
      radiusUnits: "pixels",
      getRadius: (u) => (siren(u) ? 3 + pulse : 3),
      getFillColor: colours.critical,
      updateTriggers: { getPosition: now, getRadius: now },
    }),
  );
  return [...layers, ...reportLayers(store, colours, pulse, now)];
}

function chosen(store: LiveStore, report: Report): Candidate | undefined {
  const selected = store.selection?.report === report.id ? store.selection.candidate : null;
  const id = report.verified_candidate ?? selected;
  return report.candidates.find((c) => c.id === id) ?? report.candidates[0];
}

function reportLayers(store: LiveStore, colours: Palette, pulse: number, now: number): Layer[] {
  const live = store.reports.filter((r) => r.status !== "rejected" && r.candidates.length > 0);
  const marks = live.map((report) => ({ report, place: chosen(store, report)! }));
  type Mark = (typeof marks)[number];
  const shown = marks.filter(
    (m) => m.report.status === "verified" || m.report.id === store.selection?.report,
  );
  const lines = shown.flatMap((m) =>
    m.place.lines.map((path) => ({ path: path as LonLat[], done: m.report.status === "verified" })),
  );
  return [
    new PathLayer<LonLat[]>({
      id: "what-if-roads",
      data: store.flooded,
      getPath: (d) => d,
      getColor: colours.water,
      getWidth: 8,
      widthUnits: "pixels",
      capRounded: true,
    }),
    new TextLayer<LonLat[]>({
      id: "what-if-marks",
      data: store.flooded,
      getPosition: (d) => d[Math.floor(d.length / 2)],
      getText: () => "Flooded (simulated)",
      getSize: 12,
      getColor: colours.text,
      background: true,
      getBackgroundColor: colours.water,
      fontFamily: "IBM Plex Sans, sans-serif",
    }),
    new PathLayer<(typeof lines)[number]>({
      id: "report-roads",
      data: lines,
      getPath: (d) => d.path,
      getColor: (d) => (d.done ? colours.critical : colours.warning),
      getWidth: 6,
      widthUnits: "pixels",
      capRounded: true,
    }),
    new ScatterplotLayer<Mark>({
      id: "report-marks",
      data: marks,
      getPosition: (m) => [m.place.lon, m.place.lat],
      radiusUnits: "pixels",
      stroked: true,
      filled: false,
      getRadius: (m) => (m.report.status === "pending" ? 12 + 4 * pulse : 12),
      getLineColor: (m) => (m.report.status === "pending" ? colours.warning : colours.critical),
      getLineWidth: 2.5,
      lineWidthUnits: "pixels",
      pickable: true,
      updateTriggers: { getRadius: now },
    }),
  ];
}
