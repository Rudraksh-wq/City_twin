import { Droplets } from "lucide-react";

import { sourcesUrl } from "../api";
import type { View } from "../live/store";
import { count } from "./format";
import { Tabs } from "./Tabs";

const CONNECTION = { live: "Connected", connecting: "Connecting", offline: "Reconnecting" };

export function Header({ view }: { view: View }) {
  const closed = view.flood.filter((p) => p.status === "closed").length;
  return (
    <header className="topbar">
      <h1>CityCare Twin BLR</h1>
      <Tabs current="dispatcher" />
      <span className="caption">
        {view.weather?.mode === "live" ? "Live now" : `Replaying ${view.scenario?.caption}`}
      </span>
      {view.status.scripted && (
        <span className="meta" data-testid="scripted">
          Scripted demo: a script is acting as coordinator
        </span>
      )}
      {view.weather?.what_if && (
        <span className="what-if" role="status">
          Simulated what-if: {view.weather.what_if}
        </span>
      )}
      <span className="water" data-testid="closed-points">
        <Droplets size={14} aria-hidden />
        {count(closed)} flood points closed
      </span>
      <span className="spacer" />
      <a href={sourcesUrl} target="_blank" rel="noreferrer">
        Data sources
      </a>
      <span className={`connection ${view.connection}`} role="status">
        {CONNECTION[view.connection]}
      </span>
    </header>
  );
}
