import { actions } from "../api";
import type { FloodPoint, Preset } from "../contract/types";
import type { View } from "../live/store";
import { Panel } from "./Panel";

const PRESETS: [Preset, string][] = [
  ["light", "Light rain"],
  ["heavy", "Heavy rain"],
  ["extreme", "Extreme rain"],
  ["storm_2022", "Apply the 2022 storm to today's conditions"],
];

const NAMES = { normal: "Normal", watch: "Watch", closing: "Closing", closed: "Closed" };

/** Closed first, then the points nearest to closing. */
export function nearestToClosing(points: FloodPoint[], limit = 8): FloodPoint[] {
  return [...points]
    .sort((a, b) => a.mm_to_close - b.mm_to_close || a.name.localeCompare(b.name))
    .slice(0, limit);
}

export function WeatherPanel(props: { view: View; perform: (a: Promise<unknown>) => void }) {
  const { view, perform } = props;
  const weather = view.weather;
  if (!weather) return null;
  const live = weather.mode === "live";
  const value = (n: number | null | undefined, unit: string) =>
    n === null || n === undefined ? "no data" : `${n} ${unit}`;
  const rows: [string, string][] = [
    ["Condition", weather.condition ?? "no data"],
    ["Temperature", value(weather.temperature_c, "°C")],
    ["Rain now", value(weather.rain_rate_mm, "mm")],
    ["Humidity", value(weather.humidity_percent, "%")],
    ["Wind", value(weather.wind_kmh, "km/h")],
    ["Past 24 h", value(weather.last_24h_mm, "mm")],
    ["Next 6 h, forecast", value(weather.next_6h_mm, "mm")],
    ["Next 24 h, forecast", value(weather.next_24h_mm, "mm")],
  ];
  const affected = view.flood.some((p) => p.status !== "normal");
  return (
    <Panel
      title="Weather"
      labels={[weather.what_if || !live ? "Simulated" : "Real"]}
      note="Current weather is a model estimate from the named source. Flood effects are estimated"
      className="weather"
    >
      <div className="scroll">
        <div className="block">
          <div className="tabs">
            <button aria-pressed={!live} onClick={() => perform(actions.mode("replay"))}>
              Replay
            </button>
            <button aria-pressed={live} onClick={() => perform(actions.mode("live"))}>
              Live now
            </button>
          </div>
          <p className="meta">
            {live
              ? "The twin follows today's weather in real time."
              : "The map is replaying a past storm. The readings below are today's."}
          </p>
        </div>
        <dl>
          {rows.map(([name, text]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{text}</dd>
            </div>
          ))}
        </dl>
        <div className="block meta">
          <span>Source: {weather.source}</span>
          {weather.updated && (
            <span>
              {weather.stale ? "Stale, last updated " : "Updated "}
              {weather.updated.slice(11, 16)}
            </span>
          )}
        </div>
        <div className="block">
          <strong>Weather impact</strong>
          <span className="meta">Estimated from rain against assumed flood thresholds</span>
          {!affected && <p data-testid="no-impact">No flood impact right now. Nearest to closing:</p>}
          {nearestToClosing(view.flood).map((p) => (
            <div key={p.id} className="flood-row">
              <span>{p.name}</span>
              <span className="meta">
                {NAMES[p.status]}
                {p.status !== "closed" && `, ${p.mm_to_close.toFixed(0)} mm more`}
              </span>
            </div>
          ))}
        </div>
        <div className="block">
          <strong>What-if rain</strong>
          <span className="meta">Simulated. It never counts as observed weather.</span>
          <div className="samples">
            {PRESETS.map(([preset, name]) => (
              <button key={preset} onClick={() => perform(actions.whatIf(preset))}>
                {name}
              </button>
            ))}
            <button disabled={!weather.what_if} onClick={() => perform(actions.resetWhatIf())}>
              Reset to live
            </button>
          </div>
        </div>
      </div>
    </Panel>
  );
}
