import type { Impact, SimStatus } from "../contract/types";
import { count } from "./format";
import { Panel } from "./Panel";

export function ImpactPanel({ impact, status }: { impact: Impact; status: SimStatus }) {
  const approved = status.plan_approved;
  const rows: [string, string, string?][] = [
    ["Wards losing timely access", count(impact.wards_losing_access)],
    ["Residents in that area (2011 census)", count(impact.residents_losing_access), "residents"],
    [
      "Ambulance minutes saved by the plan",
      approved ? impact.ambulance_minutes_saved.toFixed(1) : "No plan yet",
    ],
    [
      "Hospitals kept below capacity",
      approved ? count(impact.hospitals_kept_below_capacity) : "No plan yet",
    ],
    ["Calls waiting", `${impact.calls_waiting} of ${impact.calls}`],
  ];
  return (
    <Panel
      title="Impact"
      labels={["Estimated", "Simulated"]}
      note="Residents are estimated from census data. Calls and savings are simulated"
      className="impact"
    >
      <dl>
        {rows.map(([name, value, id]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd data-testid={id}>{value}</dd>
          </div>
        ))}
      </dl>
      {approved && (
        <p className="panel-note">Compared with the same rain and calls without the plan.</p>
      )}
    </Panel>
  );
}
