import { useState } from "react";

import type { Drafts } from "../contract/types";
import { Panel } from "./Panel";

type Tab = "hospital" | "police";

function download(name: string, text: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
}

export function DraftsPanel({ drafts }: { drafts: Drafts | null | undefined }) {
  const [tab, setTab] = useState<Tab>("hospital");
  const [copied, setCopied] = useState<string | null>(null);
  if (!drafts) {
    return (
      <Panel title="Drafts" labels={["Simulated"]} className="drafts">
        <p className="empty">Drafts appear after a plan is approved.</p>
      </Panel>
    );
  }
  const items =
    tab === "hospital"
      ? (drafts.prealerts ?? []).map((d) => ({
          id: d.ambulance_id,
          title: `${d.ambulance_id} to ${d.hospital}, about ${d.eta_minutes} min`,
          warning: d.stale ? `Bed figure is ${d.capacity_age_minutes} min old` : null,
          text: d.text,
        }))
      : (drafts.police ?? []).map((d) => ({
          id: d.ambulance_id,
          title: `${d.ambulance_id} to ${d.hospital}, about ${d.eta_minutes} min`,
          warning: null,
          text: d.text,
        }));
  return (
    <Panel title="Drafts" labels={["Simulated"]} className="drafts">
      <p className="draft-banner">{drafts.banner}</p>
      <div className="tabs" role="tablist">
        <button
          role="tab"
          aria-selected={tab === "hospital"}
          aria-pressed={tab === "hospital"}
          onClick={() => setTab("hospital")}
        >
          Hospital pre-alert
        </button>
        <button
          role="tab"
          aria-selected={tab === "police"}
          aria-pressed={tab === "police"}
          onClick={() => setTab("police")}
        >
          Traffic police
        </button>
      </div>
      <ul className="scroll">
        {items.length === 0 && <li className="empty">No ambulance is on a call right now.</li>}
        {items.map((item) => (
          <li key={`${tab}-${item.id}`} className="draft" data-testid={`draft-${tab}`}>
            <strong>{item.title}</strong>
            {item.warning && <span className="stale">{item.warning}</span>}
            <pre>{item.text}</pre>
            <div className="report-actions">
              <button
                onClick={() =>
                  void navigator.clipboard
                    .writeText(item.text)
                    .then(() => setCopied(`${tab}-${item.id}`))
                }
              >
                {copied === `${tab}-${item.id}` ? "Copied" : "Copy"}
              </button>
              <button onClick={() => download(`${tab}-draft-${item.id}.txt`, item.text)}>
                Download .txt
              </button>
            </div>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
