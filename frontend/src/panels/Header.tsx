import { Droplets } from "lucide-react";

import { sourcesUrl } from "../api";
import type { View } from "../live/store";
import { count } from "./format";

const CONNECTION = { live: "Connected", connecting: "Connecting", offline: "Reconnecting" };

export function Header({ view }: { view: View }) {
  const closed = view.flood.filter((p) => p.status === "closed").length;
  return (
    <header className="topbar">
      <h1>CityCare Twin BLR</h1>
      <span className="caption">Replaying {view.scenario?.label}</span>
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
