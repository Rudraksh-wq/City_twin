import type { Scenario } from "../contract/types";
import { stamp } from "./format";

const BEFORE = 6;
const AFTER = 14;
const HEIGHT = 40;

/** Hourly rain averaged over the sampled points. */
export function meanRain(rain: Scenario["rain"]): number[] {
  const series = Object.values(rain);
  return series[0]?.map((_, i) => series.reduce((sum, s) => sum + s[i], 0) / series.length) ?? [];
}

export function Timeline(props: {
  scenario: Scenario;
  rainHour: number;
  startHour: number;
  label: string;
}) {
  const rain = meanRain(props.scenario.rain);
  const first = Math.max(Math.floor(props.startHour) - BEFORE, 0);
  const shown = rain.slice(first, Math.floor(props.startHour) + AFTER);
  const wettest = Math.max(...shown, 0);
  const peak = Math.max(wettest, 1); // scale; a dry series draws no bars
  const cursor = Math.min(Math.max(props.rainHour - first, 0), shown.length);
  return (
    <figure className="timeline">
      <figcaption>
        <span>Rain, mm per hour</span>
        <span className="tag">{props.label}</span>
        <span className="meta">peak {wettest.toFixed(wettest < 10 ? 1 : 0)} mm/h in view</span>
      </figcaption>
      <svg
        viewBox={`0 0 ${shown.length} ${HEIGHT}`}
        preserveAspectRatio="none"
        role="img"
        aria-label="Rainfall timeline"
      >
        {shown.map((mm, i) => (
          <rect
            key={i}
            className={i < cursor ? "past" : "ahead"}
            x={i + 0.1}
            width={0.8}
            y={HEIGHT - (mm / peak) * HEIGHT}
            height={(mm / peak) * HEIGHT}
          >
            <title>{`${stamp(props.scenario.hours[first + i])}: ${mm.toFixed(1)} mm`}</title>
          </rect>
        ))}
        <line className="cursor" x1={cursor} x2={cursor} y1={0} y2={HEIGHT} />
      </svg>
      <div className="axis">
        <span>{stamp(props.scenario.hours[first])}</span>
        <span>{stamp(props.scenario.hours[first + shown.length - 1])}</span>
      </div>
    </figure>
  );
}
