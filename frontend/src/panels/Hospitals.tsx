import { Hospital as HospitalIcon } from "lucide-react";

import type { Hospital } from "../contract/types";
import { occupancy, occupancyLevel, percent } from "./format";
import { Panel } from "./Panel";

export function Hospitals(props: { hospitals: Hospital[]; onOpen: (id: string) => void }) {
  const { hospitals, onOpen } = props;
  const ordered = [...hospitals].sort((a, b) => occupancy(b) - occupancy(a));
  return (
    <Panel
      title="Hospitals"
      labels={["Real", "Estimated", "Simulated"]}
      note="Real names and locations, estimated bed counts, simulated occupancy"
      className="hospitals"
    >
      <p className="panel-note">Real locations, estimated beds, simulated occupancy</p>
      <ul className="scroll">
        {ordered.map((h) => (
          <li key={h.id} className="hospital" data-testid="hospital" title={h.capacity_source}>
            <button
              className="hospital-open"
              onClick={() => onOpen(h.id)}
              aria-label={`Open emergency room of ${h.name}`}
            >
              <span className="hospital-name">
                <HospitalIcon size={14} aria-hidden />
                <span>{h.name}</span>
              </span>
            </button>
            <div
              className="bar"
              role="meter"
              aria-label={`${h.name} beds occupied`}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round(occupancy(h) * 100)}
            >
              <span
                className={`fill ${occupancyLevel(h)}`}
                style={{ width: percent(Math.min(occupancy(h), 1)) }}
              />
            </div>
            <div className="hospital-figures">
              <span>{percent(occupancy(h))} full</span>
              <span>
                ICU {h.occupied_icu}/{h.icu_beds}
              </span>
              <span>
                {h.access_routes} {h.access_routes === 1 ? "route in" : "routes in"}
              </span>
            </div>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
