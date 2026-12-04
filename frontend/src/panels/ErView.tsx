import { Pause, Play, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { getJson } from "../api";
import type { ErView as View } from "../contract/types";
import { stamp } from "./format";

const PLAY_MS = 250;
const STAGES = {
  nursing: "nurse",
  doctor: "doctor",
  investigation: "tests",
  shifting: "to ward",
  boarding: "no ward bed",
} as const;
const COLOURS = ["red", "yellow", "green"] as const;

type Figures = NonNullable<View["now"]>;

const ROWS: [string, (f: Figures) => string][] = [
  ["Patients arriving", (f) => f.arrivals.toFixed(0)],
  ["People waiting for a bed, average", (f) => f.mean_queue.toFixed(1)],
  ["Longest queue", (f) => f.longest_queue.toFixed(1)],
  ["Time with every bed in use", (f) => `${Math.round(f.full_share * 100)}%`],
  ["Waiting for a ward bed at the end", (f) => f.boarding_at_end.toFixed(1)],
];

function Playback({ view }: { view: View }) {
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const last = view.frames.length - 1;
  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => setIndex((i) => Math.min(i + 1, last)), PLAY_MS);
    return () => clearInterval(timer);
  }, [playing, last]);
  const frame = view.frames[Math.min(index, last)];
  const running = playing && index < last;
  return (
    <section className="er-playback" aria-label="One simulated run">
      <div className="er-controls">
        <button
          onClick={() => {
            if (index >= last) setIndex(0);
            setPlaying(!running);
          }}
        >
          {running ? <Pause size={14} aria-hidden /> : <Play size={14} aria-hidden />}
          {running ? "Pause" : "Play one run"}
        </button>
        <input
          type="range"
          aria-label="Minutes from now"
          min={0}
          max={last}
          value={index}
          onChange={(e) => {
            setPlaying(false);
            setIndex(Number(e.target.value));
          }}
        />
        <span className="er-minute">+{frame.minute} min</span>
      </div>
      <p className="er-waiting" data-testid="er-waiting">
        Waiting: {COLOURS.map((c) => `${frame.waiting[c]} ${c}`).join(", ")}
      </p>
      <ol className="er-beds">
        {frame.beds.map((slot, i) => (
          <li key={i} className={slot ? `er-bed ${slot.triage}` : "er-bed free"} data-testid="er-bed">
            <strong>{slot ? slot.triage : "free"}</strong>
            <span>{slot ? STAGES[slot.stage] : `bed ${i + 1}`}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}

export function ErView({ hospitalId, onClose }: { hospitalId: string; onClose: () => void }) {
  const [view, setView] = useState<View | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const load = useCallback(() => {
    getJson<View>(`/api/hospitals/${hospitalId}/er`)
      .then((found) => {
        setView(found);
        setProblem(null);
      })
      .catch((error: Error) => setProblem(error.message));
  }, [hospitalId]);
  useEffect(load, [load]);
  const current = view?.hospital_id === hospitalId ? view : null;

  return (
    <div className="er" role="dialog" aria-label="Emergency room">
      <header className="panel-head">
        <h2>{current ? `Emergency room: ${current.name}` : "Emergency room"}</h2>
        <span className="tags">
          <span className="tag">Estimated</span>
          <span className="tag">Simulated</span>
        </span>
        <button onClick={load}>Update to now</button>
        <button onClick={onClose} aria-label="Close emergency room">
          <X size={14} aria-hidden />
          Close
        </button>
      </header>
      <div className="er-body">
        {problem && (
          <p className="problem" role="alert">
            {problem}
          </p>
        )}
        {!current && !problem && <p className="empty">Running the room</p>}
        {current && (
          <>
            <p>
              Next {current.horizon_hours} h from {stamp(current.clock)}. {current.ed_beds} emergency
              beds, arrivals {current.arrival_multiplier.toFixed(1)} times a dry day,{" "}
              {current.free_inpatient_beds} ward beds free.
            </p>
            {current.arrival_multiplier === 0 && (
              <p className="stale">The twin currently sends nobody here: check its access roads.</p>
            )}
            {current.now && current.dry_day ? (
              <>
                <table className="er-table">
                  <thead>
                    <tr>
                      <th scope="col">Average of {current.runs} runs</th>
                      <th scope="col">Now</th>
                      <th scope="col">Dry day</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ROWS.map(([label, show]) => (
                      <tr key={label}>
                        <th scope="row">{label}</th>
                        <td>{show(current.now!)}</td>
                        <td>{show(current.dry_day!)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <Playback key={`${current.hospital_id}-${current.clock}`} view={current} />
              </>
            ) : (
              <p className="stale" data-testid="er-overfull">
                No figures. The published numbers for a {current.category} ask for{" "}
                {current.dry_day_load.toFixed(1)} times the beds available even on a dry day, so a
                queue would only measure how long the model had run.
              </p>
            )}
            <p className="meta">
              Typical figures for a {current.category}, not measurements of this one: bed and patient
              numbers from the AIIMS report to NITI Aayog, triage mix and timings from a 300-patient
              study in Dehradun. Staff are not modelled. See data sources.
            </p>
          </>
        )}
      </div>
    </div>
  );
}
