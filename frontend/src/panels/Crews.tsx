import { actions } from "../api";
import type { Ambulance, ChangeRequest, Hospital } from "../contract/types";
import { Panel } from "./Panel";

const REPORTED: Record<string, string> = {
  available: "available",
  to_patient: "en route to patient",
  patient_on_board: "patient on board",
  to_hospital: "en route to hospital",
  arrived: "arrived at hospital",
  handed_over: "patient handed over",
};

/** What driver views report, and the changes they ask for. Hidden until a crew says something. */
export function Crews(props: {
  ambulances: Ambulance[];
  requests: ChangeRequest[];
  hospitals: Hospital[];
  perform: (action: Promise<unknown>) => void;
}) {
  const crews = props.ambulances.filter((a) => a.crew);
  const open = props.requests.filter((r) => r.status === "open");
  if (!crews.length && !open.length) return null;
  const name = (id: string | null) => props.hospitals.find((h) => h.id === id)?.name;
  return (
    <Panel title="Crews" labels={["Simulated"]} className="crews">
      <ul className="scroll">
        {open.map((r) => (
          <li key={r.id} data-testid="request">
            <p>
              {r.unit} asks to go to {r.hospital_name}
            </p>
            <div className="report-actions">
              <button
                className="primary"
                onClick={() => props.perform(actions.decideRequest(r.id, true))}
              >
                Approve change
              </button>
              <button onClick={() => props.perform(actions.decideRequest(r.id, false))}>
                Decline
              </button>
            </div>
          </li>
        ))}
        {crews.map((a) => (
          <li key={a.id} data-testid="crew">
            <p>
              {a.id}: {REPORTED[a.crew!]}
              {name(a.destination_id) && <span className="meta"> · {name(a.destination_id)}</span>}
            </p>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
