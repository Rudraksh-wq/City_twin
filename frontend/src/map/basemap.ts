import maplibregl, { type StyleSpecification } from "maplibre-gl";

const TILE_STYLE = "https://tiles.openfreemap.org/styles/dark";
const STYLE_TIMEOUT_MS = 6000;
const TILE_ERROR_LIMIT = 4;

export function blankStyle(): StyleSpecification {
  const background = getComputedStyle(document.documentElement).getPropertyValue("--bg").trim();
  return {
    version: 8,
    sources: {},
    layers: [{ id: "background", type: "background", paint: { "background-color": background } }],
  };
}

export const offlineForced = () =>
  new URLSearchParams(window.location.search).get("basemap") === "offline";

export const initialStyle = (forced: boolean) => (forced ? blankStyle() : TILE_STYLE);

/**
 * Falls back to a blank style when online tiles do not load, and asks the caller to draw the
 * cached roads instead. Returns a function that stops watching.
 */
export function attachBasemap(
  map: maplibregl.Map,
  forced: boolean,
  drawOffline: () => Promise<void>,
): () => void {
  let fallen = false;
  let loaded = false;
  let stopped = false;
  let tileErrors = 0;
  const fallBack = () => {
    if (fallen || stopped) return;
    fallen = true;
    if (!forced) map.setStyle(blankStyle());
    drawOffline().catch(() => (fallen = false));
  };
  const timer = setTimeout(() => !loaded && fallBack(), STYLE_TIMEOUT_MS);
  map.once("load", () => {
    loaded = true;
    clearTimeout(timer);
  });
  map.on("error", () => {
    if (!loaded || ++tileErrors >= TILE_ERROR_LIMIT) fallBack();
  });
  if (forced) fallBack();
  return () => {
    stopped = true;
    clearTimeout(timer);
  };
}
