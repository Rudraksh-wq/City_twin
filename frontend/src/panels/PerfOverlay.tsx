import { useEffect, useState } from "react";

import { getJson } from "../api";
import type { Perf } from "../contract/types";
import { perf } from "../live/perf";
import type { LiveStore } from "../live/store";

const kb = (bytes: number) => (bytes / 1024).toFixed(1);

/** Development only. */
export function PerfOverlay({ store }: { store: LiveStore }) {
  const [text, setText] = useState("");
  useEffect(() => {
    const timer = setInterval(() => {
      void getJson<Perf>("/api/perf")
        .then((p) =>
          setText(
            `${perf.fps} fps | tick ${p.mean_ms.toFixed(1)} ms, max ${p.max_ms.toFixed(1)} | ` +
              `message ${kb(store.lastBytes)} KB | snapshot ${kb(p.snapshot_bytes)} KB, ` +
              `${kb(p.snapshot_wire_bytes)} on wire | tick ${kb(p.tick_wire_bytes)} on wire`,
          ),
        )
        .catch(() => undefined);
    }, 1000);
    return () => clearInterval(timer);
  }, [store]);
  return text ? <div className="perf">{text}</div> : null;
}
