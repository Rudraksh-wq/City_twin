import { Clock, Pause, Play } from "lucide-react";

import { actions } from "../api";
import type { Speed } from "../contract/types";
import type { View } from "../live/store";
import { stamp } from "./format";
import { Timeline } from "./Timeline";

const SPEEDS: Speed[] = [1, 10, 30, 60];

export function Controls({ view, perform }: { view: View; perform: (a: Promise<unknown>) => void }) {
  const { status, scenario } = view;
  return (
    <footer className="controls">
      <button className="primary" onClick={() => perform(actions.run())}>
        Run flood scenario
      </button>
      <button onClick={() => perform(actions.demo())}>Run scripted demo</button>
      <button
        onClick={() => perform(status.running ? actions.pause() : actions.start())}
        disabled={status.finished}
      >
        {status.running ? <Pause size={14} aria-hidden /> : <Play size={14} aria-hidden />}
        {status.running ? "Pause" : "Play"}
      </button>
      <button onClick={() => perform(actions.reset())}>Reset</button>
      <label>
        Speed
        <select
          value={status.speed}
          disabled={view.weather?.mode === "live"}
          onChange={(e) => perform(actions.speed(Number(e.target.value) as Speed))}
        >
          {SPEEDS.map((speed) => (
            <option key={speed} value={speed}>
              {speed}x
            </option>
          ))}
        </select>
      </label>
      <div className="clock" data-testid="clock">
        <Clock size={14} aria-hidden />
        <span>{stamp(view.clock)}</span>
        <small>
          {view.weather?.mode === "live"
            ? "Live time"
            : status.finished
              ? "Replay finished"
              : "Replay time"}
        </small>
      </div>
      {scenario && (
        <Timeline
          scenario={scenario}
          rainHour={view.rainHour}
          startHour={scenario.start_hour}
          label={view.weather?.mode === "live" ? "Real (live weather)" : "Estimated"}
        />
      )}
    </footer>
  );
}
