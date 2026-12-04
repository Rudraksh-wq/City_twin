import "maplibre-gl/dist/maplibre-gl.css";

import type { PickingInfo } from "@deck.gl/core";
import { MapboxOverlay } from "@deck.gl/mapbox";
import type { FeatureCollection } from "geojson";
import maplibregl from "maplibre-gl";
import { type ReactNode, useEffect, useRef, useState } from "react";

import { actions, getJson } from "../api";
import { perf } from "../live/perf";
import type { LiveStore } from "../live/store";
import { attachBasemap, initialStyle, offlineForced } from "./basemap";
import { buildLayers, type Backdrop, type RoadLine } from "./layers";
import { palette } from "./palette";

const FRAME_MS = 12;
const SLOW_FRAME_MS = 50;

function boundsOf(wards: FeatureCollection): maplibregl.LngLatBounds {
  const bounds = new maplibregl.LngLatBounds();
  const visit = (value: unknown) => {
    const list = value as unknown[];
    if (typeof list[0] === "number") bounds.extend(list as [number, number]);
    else list.forEach(visit);
  };
  for (const feature of wards.features) {
    if ("coordinates" in feature.geometry) visit(feature.geometry.coordinates);
  }
  return bounds;
}

function tooltip({ object, layer }: PickingInfo) {
  if (!object || !layer) return null;
  let text: string | null = null;
  if (layer.id === "hospitals") text = object.name;
  if (layer.id === "report-marks") text = `${object.report.id}: ${object.report.status}`;
  if (layer.id === "flood-points") text = `${object.name}: ${object.status}`;
  if (layer.id === "ambulances") {
    text = `${object.view.id}: ${String(object.view.status).replaceAll("_", " ")}`;
    if (object.view.crew) text += `, crew says ${String(object.view.crew).replaceAll("_", " ")}`;
  }
  return text ? { text, className: "map-tip", style: {} } : null;
}

export function MapView(props: {
  store: LiveStore;
  onHospital: (id: string) => void; // must be stable, or the map is rebuilt
  children?: ReactNode;
}) {
  const { store, onHospital, children } = props;
  const container = useRef<HTMLDivElement>(null);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    const forced = offlineForced();
    const map = new maplibregl.Map({
      container: container.current!,
      style: initialStyle(forced),
      center: [77.645, 12.925],
      zoom: 12.4,
      attributionControl: { compact: true, customAttribution: "Roads © OpenStreetMap" },
    });
    const overlay = new MapboxOverlay({
      layers: [],
      getTooltip: tooltip,
      onClick: ({ object, layer }: PickingInfo) => {
        if (!store.picking && layer?.id === "hospitals") onHospital(object.id);
      },
    });
    map.addControl(overlay);
    map.on("click", (event) => {
      const report = store.picking;
      if (!report) return;
      store.pick(null);
      actions
        .locate(report, event.lngLat.lng, event.lngLat.lat)
        .then((found) => {
          store.upsert(found);
          store.select(found.id, "manual");
        })
        .catch(() => store.pick(report));
    });
    const backdrop: Backdrop = { wards: null, roads: null };
    const colours = palette();
    let frame = 0;
    let disposed = false;
    const detach = attachBasemap(map, forced, () => {
      setOffline(true);
      return getJson<{ lines: RoadLine[] }>("/api/roads").then((data) => {
        backdrop.roads = data.lines;
      });
    });

    getJson<FeatureCollection>("/api/wards")
      .then((wards) => {
        if (disposed) return;
        backdrop.wards = wards;
        map.fitBounds(boundsOf(wards), { padding: 16, duration: 0 });
      })
      .catch(() => undefined);

    let drawn = 0;
    let previous = 0;
    let gap = 16; // smoothed time between animation frames
    const draw = (now: number) => {
      if (previous) gap += (Math.min(now - previous, 1000) - gap) * 0.1;
      previous = now;
      // About 60 redraws a second at most, and far fewer on a machine that cannot keep up,
      // so that messages and clicks are still handled.
      const wait = gap > SLOW_FRAME_MS ? Math.min(gap * 4, 1000) : FRAME_MS;
      if (now - drawn >= wait) {
        drawn = now;
        perf.frame(now);
        overlay.setProps({ layers: buildLayers(store, backdrop, colours, now) });
      }
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);

    return () => {
      disposed = true;
      detach();
      cancelAnimationFrame(frame);
      map.remove();
    };
  }, [store, onHospital]);

  return (
    <section className="map" aria-label="Map of South-East Bengaluru">
      <div ref={container} className="map-canvas" />
      <ul className="legend">
        <li>
          <span className="key key-ambulance" />
          Ambulance
        </li>
        <li>
          <span className="key key-hospital" />
          Hospital, ring shows occupancy
        </li>
        <li>
          <span className="key key-water" />
          Flooded road or point
        </li>
        <li>
          <span className="key key-ward" />
          Ward beyond timely access
        </li>
      </ul>
      {offline && <p className="map-note">Offline basemap drawn from cached roads</p>}
      {children}
    </section>
  );
}
