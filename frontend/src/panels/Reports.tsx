import { useEffect, useRef, useState } from "react";

import { actions, getJson } from "../api";
import type { Report, SampleReport } from "../contract/types";
import type { LiveStore, View } from "../live/store";
import { percent, stamp } from "./format";
import { Panel } from "./Panel";

interface Props {
  view: View;
  store: LiveStore;
  perform: (action: Promise<unknown>) => void;
}

export function Reports({ view, store, perform }: Props) {
  const [text, setText] = useState("");
  const [samples, setSamples] = useState<SampleReport[]>([]);
  const [reading, setReading] = useState(0); // reports still being read, which can take seconds

  useEffect(() => {
    getJson<SampleReport[]>("/api/reports/samples")
      .then(setSamples)
      .catch(() => undefined);
  }, []);

  const submit = (message: string) => {
    setReading((n) => n + 1);
    setText(""); // the box is free for the next report at once
    perform(
      actions
        .report(message)
        .then((report) => {
          store.upsert(report);
          store.select(report.id);
        })
        .catch((error) => {
          setText((typed) => typed || message);
          throw error;
        })
        .finally(() => setReading((n) => n - 1)),
    );
  };

  return (
    <Panel title="Citizen reports" labels={["Simulated"]} className="reports">
      <div className="scroll">
        <form
          className="report-form"
          onSubmit={(e) => {
            e.preventDefault();
            if (text.trim()) submit(text);
          }}
        >
          <textarea
            aria-label="Report text, English or Kannada"
            placeholder="Report text, English or Kannada"
            rows={3}
            maxLength={500}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <button className="primary" type="submit" disabled={!text.trim()}>
            Submit report
          </button>
          {reading > 0 && <p className="meta">Reading the report</p>}
          <p className="meta">Simulated sample reports</p>
          <div className="samples">
            {samples.map((s) => (
              <button
                key={s.id}
                type="button"
                title={s.text}
                data-testid={`sample-${s.id}`}
                onClick={() => submit(s.text)}
              >
                <span lang={s.language}>{s.text.slice(0, 28)}</span>
              </button>
            ))}
          </div>
        </form>
        <ul>
          {view.reports.map((report) => (
            <ReportItem key={report.id} report={report} view={view} store={store} perform={perform} />
          ))}
        </ul>
      </div>
    </Panel>
  );
}

const TRANSLATION: Record<Report["translation"], string> = {
  gemini: "Machine translated by Gemini",
  openai: "Machine translated by OpenAI",
  sample: "Prepared translation of a sample report",
  original: "",
  unavailable: "Translation unavailable, showing original text",
};

function ReportItem({ report, view, store, perform }: Props & { report: Report }) {
  const [slow, setSlow] = useState(false);
  const open = view.selection?.report === report.id;
  const choice = open ? view.selection?.candidate : (report.candidates[0]?.id ?? null);
  const pending = report.status === "pending";
  const item = useRef<HTMLLIElement>(null);
  // Bring a newly opened report and its buttons into view.
  useEffect(() => {
    if (open) item.current?.scrollIntoView?.({ block: "start", behavior: "smooth" });
  }, [open]);
  const status = pending
    ? "Unverified"
    : report.status === "verified"
      ? `Verified, road ${report.effect === "slow" ? "slowed" : "closed"}`
      : "Rejected";
  return (
    <li ref={item} className={`report ${report.status}`} data-testid="report">
      <button type="button" onClick={() => store.select(report.id)} aria-expanded={open}>
        {report.id} · {status}
      </button>
      <p lang={report.language}>{report.original}</p>
      {report.language === "kn" && report.translation !== "unavailable" && <p>{report.english}</p>}
      {report.language === "kn" && <p className="meta">{TRANSLATION[report.translation]}</p>}
      <p className="meta">
        {report.issue.replaceAll("_", " ")} · {report.label} · {stamp(report.received_clock)}
      </p>
      {open && pending && (
        <>
          <label className="candidate">
            <input type="checkbox" checked={slow} onChange={(e) => setSlow(e.target.checked)} />
            Slow the road instead of closing it
          </label>
          <div className="report-actions">
            <button
              className="primary"
              disabled={!choice}
              onClick={() =>
                perform(
                  actions.verify(report.id, choice!, slow ? "slow" : "close").then((r) => {
                    store.upsert(r);
                  }),
                )
              }
            >
              Verify road
            </button>
            <button
              onClick={() => perform(actions.reject(report.id).then((r) => store.upsert(r)))}
            >
              Reject
            </button>
            <button onClick={() => store.pick(view.picking === report.id ? null : report.id)}>
              {view.picking === report.id ? "Click a road on the map" : "Pick road on map"}
            </button>
          </div>
          {report.candidates.length === 0 && (
            <p>No place recognised. Pick the road on the map.</p>
          )}
          {report.candidates.map((c) => (
            <label key={c.id} className="candidate">
              <input
                type="radio"
                name={report.id}
                checked={choice === c.id}
                onChange={() => store.select(report.id, c.id)}
              />
              <span>
                {c.place}
                {c.confidence !== null && ` (match ${percent(c.confidence)})`}
                <span>Context, not proof: {c.context.join(". ")}</span>
              </span>
            </label>
          ))}
        </>
      )}
    </li>
  );
}
