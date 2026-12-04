import { useEffect, useState } from "react";

import { getJson } from "../api";
import type { Perf } from "../contract/types";
import { perf } from "../live/perf";
import type { LiveStore } from "../live/store";

/** Development only. */
export function PerfOverlay({ store }: { store: LiveStore }) {
  const [text, setText] = useState("");
  useEffect(() => {
    const timer = setInterval(() => {
      void getJson<Perf>("/api/perf")
        .then((p) =>
          setText(
            `${perf.fps} fps | tick ${p.mean_ms.toFixed(1)} ms, max ${p.max_ms.toFixed(1)} | ` +
              `message ${(store.lastBytes / 1024).toFixed(1)} KB`,
          ),
        )
        .catch(() => undefined);
    }, 1000);
    return () => clearInterval(timer);
  }, [store]);
  return text ? <div className="perf">{text}</div> : null;
}
