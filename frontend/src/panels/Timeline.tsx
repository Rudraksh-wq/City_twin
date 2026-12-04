import type { Scenario } from "../contract/types";
import { stamp } from "./format";

const BEFORE = 6;
const AFTER = 14;
const HEIGHT = 40;

const HOUR_MS = 3_600_000;

/** The local time `index` hours after `first`, both as "2022-09-04T15:00". */
export function hourAt(first: string, index: number): string {
  return new Date(Date.parse(`${first}Z`) + index * HOUR_MS).toISOString().slice(0, 16);
}

export function Timeline(props: {
  scenario: Scenario;
  rainHour: number;
  startHour: number;
  label: string;
}) {
  const rain = props.scenario.rain_mean;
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
            <title>{`${stamp(hourAt(props.scenario.first_hour, first + i))}: ${mm.toFixed(1)} mm`}</title>
          </rect>
        ))}
        <line className="cursor" x1={cursor} x2={cursor} y1={0} y2={HEIGHT} />
      </svg>
      <div className="axis">
        <span>{stamp(hourAt(props.scenario.first_hour, first))}</span>
        <span>{stamp(hourAt(props.scenario.first_hour, first + shown.length - 1))}</span>
      </div>
    </figure>
  );
}
