import "maplibre-gl/dist/maplibre-gl.css";

import type { Layer } from "@deck.gl/core";
import { PathLayer, ScatterplotLayer, TextLayer } from "@deck.gl/layers";
import { MapboxOverlay } from "@deck.gl/mapbox";
import maplibregl from "maplibre-gl";
import { useEffect, useRef, useState } from "react";

import { getJson } from "../api";
import type { DriverHospital, FloodPoint } from "../contract/types";
import { remaining, type LonLat } from "../live/geometry";
import { perf } from "../live/perf";
import { attachBasemap, initialStyle, offlineForced } from "../map/basemap";
import type { RoadLine } from "../map/layers";
import { palette, type Palette } from "../map/palette";
import type { DriverStore } from "./store";

const ZOOM = 16;
const PITCH = 45;
const FRAME_MS = 12;

type Water = { path: LonLat[]; closed: boolean };
type Spot = DriverHospital & { position: LonLat };
type Mark = { id: string; position: LonLat; text: string };

/** Layers that only change when the plan does. */
function fixedParts(store: DriverStore) {
  const plan = store.plan;
  const { flood_roads, flood_points, hospitals } = store.details;
  const closed = new Set(plan?.closed ?? []);
  const water: Water[] = [
    ...[...closed, ...(plan?.closing ?? [])].flatMap((id) =>
      (flood_roads[id] ?? []).map((path) => ({ path, closed: closed.has(id) })),
    ),
    ...(plan?.reported_lines ?? []).map((path) => ({ path, closed: true })),
  ];
  const marks: Mark[] = (flood_points as unknown as FloodPoint[])
    .filter((p) => closed.has(p.id))
    .map((p) => ({ id: p.id, position: [p.lon, p.lat], text: "Flooded" }));
  const places = new Map(hospitals.map((h) => [h.id, [h.lon, h.lat] as LonLat]));
  const spots: Spot[] = (plan?.hospitals ?? []).flatMap((h) => {
    const position = places.get(h.id);
    return position ? [{ ...h, position }] : [];
  });
  return { water, marks, spots };
}

function layers(
  store: DriverStore,
  parts: ReturnType<typeof fixedParts>,
  roads: RoadLine[] | null,
  colours: Palette,
  position: LonLat | null,
): Layer[] {
  const plan = store.plan;
  const drive = store.drive;
  const route = (plan?.route ?? []) as LonLat[];
  const share = plan && drive && plan.total_m > 0 ? drive.along_m / plan.total_m : 0;
  const next = drive?.next_index != null ? plan?.instructions[drive.next_index] : undefined;
  const end = route.at(-1);
  return [
    roads &&
      new PathLayer<RoadLine>({
        id: "offline-roads",
        data: roads,
        getPath: (d) => d.path,
        getColor: colours.road,
        getWidth: (d) => (d.major ? 6 : 3),
        widthUnits: "pixels",
      }),
    new PathLayer<LonLat[]>({
      id: "route",
      data: route.length > 1 ? [remaining(route, share)] : [],
      getPath: (d) => d,
      getColor: [...colours.ambulance, 220],
      getWidth: 10,
      widthUnits: "pixels",
      capRounded: true,
      jointRounded: true,
    }),
    // Water is drawn over the route, so a flooded stretch is never hidden by it.
    new PathLayer<Water>({
      id: "water",
      data: parts.water,
      getPath: (d) => d.path,
      getColor: (d) => [...colours.water, d.closed ? 255 : 140],
      getWidth: (d) => (d.closed ? 8 : 5),
      widthUnits: "pixels",
      capRounded: true,
    }),
    new TextLayer<Mark>({
      id: "water-marks",
      data: parts.marks,
      getPosition: (d) => d.position,
      getText: (d) => d.text,
      getSize: 13,
      getColor: colours.text,
      background: true,
      getBackgroundColor: colours.water,
      fontFamily: "IBM Plex Sans, sans-serif",
    }),
    new ScatterplotLayer<Spot>({
      id: "hospitals",
      data: parts.spots,
      getPosition: (d) => d.position,
      radiusUnits: "pixels",
      billboard: true,
      getRadius: (d) => (d.id === plan?.destination.hospital_id ? 15 : 11),
      stroked: true,
      getFillColor: colours.bg,
      getLineColor: (d) => colours[d.level],
      getLineWidth: 4,
      lineWidthUnits: "pixels",
    }),
    new TextLayer<Spot>({
      id: "hospital-marks",
      data: parts.spots,
      getPosition: (d) => d.position,
      getText: () => "H",
      getSize: 13,
      getColor: colours.text,
      fontFamily: "IBM Plex Sans, sans-serif",
      fontWeight: 600,
    }),
    new ScatterplotLayer<LonLat>({
      id: "destination",
      data: end ? [end] : [],
      getPosition: (d) => d,
      radiusUnits: "pixels",
      billboard: true,
      getRadius: 8,
      getFillColor: colours.critical,
      stroked: true,
      getLineColor: colours.text,
      getLineWidth: 2,
      lineWidthUnits: "pixels",
    }),
    new ScatterplotLayer<{ lon: number; lat: number }>({
      id: "next-turn",
      data: next && next.kind !== "arrive" ? [next] : [],
      getPosition: (d) => [d.lon, d.lat],
      radiusUnits: "pixels",
      billboard: true,
      getRadius: 13,
      filled: false,
      stroked: true,
      getLineColor: colours.warning,
      getLineWidth: 5,
      lineWidthUnits: "pixels",
    }),
    new ScatterplotLayer<LonLat>({
      id: "ambulance",
      data: position ? [position] : [],
      getPosition: (d) => d,
      radiusUnits: "pixels",
      billboard: true,
      getRadius: 11,
      getFillColor: colours.ambulance,
      stroked: true,
      getLineColor: colours.critical,
      getLineWidth: 4,
      lineWidthUnits: "pixels",
    }),
  ].filter(Boolean) as Layer[];
}

/** Follows the ambulance with travel pointing up. */
export function DriverMap({ store }: { store: DriverStore }) {
  const container = useRef<HTMLDivElement>(null);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    const forced = offlineForced();
    const map = new maplibregl.Map({
      container: container.current!,
      style: initialStyle(forced),
      center: [77.645, 12.925],
      zoom: 13,
      attributionControl: { compact: true, customAttribution: "Roads © OpenStreetMap" },
    });
    const overlay = new MapboxOverlay({ layers: [] });
    map.addControl(overlay);
    let roads: RoadLine[] | null = null;
    const detach = attachBasemap(map, forced, () => {
      setOffline(true);
      return getJson<{ lines: RoadLine[] }>("/api/roads").then((data) => {
        roads = data.lines;
      });
    });
    const colours = palette();
    let parts = fixedParts(store);
    let built = -1;
    let drawn = 0;
    let frame = 0;
    const draw = (now: number) => {
      frame = requestAnimationFrame(draw);
      if (now - drawn < FRAME_MS) return;
      drawn = now;
      perf.frame(now);
      if (built !== store.version) {
        built = store.version;
        parts = fixedParts(store);
      }
      const pose = store.pose(now);
      if (pose) {
        const top = map.getContainer().clientHeight * 0.35; // more road ahead than behind
        map.jumpTo({
          center: pose.position,
          bearing: pose.heading,
          zoom: ZOOM,
          pitch: PITCH,
          padding: { top, bottom: 0, left: 0, right: 0 },
        });
      }
      overlay.setProps({ layers: layers(store, parts, roads, colours, pose?.position ?? null) });
    };
    frame = requestAnimationFrame(draw);
    return () => {
      detach();
      cancelAnimationFrame(frame);
      map.remove();
    };
  }, [store]);

  return (
    <section className="driver-map" aria-label="Navigation map">
      <div ref={container} className="map-canvas" />
      {offline && <p className="map-note">Offline basemap drawn from cached roads</p>}
    </section>
  );
}
