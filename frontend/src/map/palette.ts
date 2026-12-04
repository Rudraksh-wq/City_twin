export type Rgb = [number, number, number];

const FALLBACK = "#8b949e";

function read(name: string): Rgb {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const hex = (value || FALLBACK).replace("#", "");
  return [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16)) as Rgb;
}

/** Map colours come from the same CSS variables as the panels. */
export function palette() {
  return {
    bg: read("--bg"),
    road: read("--road"),
    text: read("--text"),
    secondary: read("--text-secondary"),
    normal: read("--normal"),
    warning: read("--warning"),
    critical: read("--critical"),
    water: read("--water"),
    ambulance: read("--ambulance"),
  };
}

export type Palette = ReturnType<typeof palette>;
