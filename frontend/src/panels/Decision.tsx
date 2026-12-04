import type { Recommendation, SimStatus } from "../contract/types";
import { stamp } from "./format";
import { Panel } from "./Panel";

export function Decision(props: {
  recommendation: Recommendation | null;
  status: SimStatus;
  onApprove: (id: string) => void;
}) {
  const { recommendation, status } = props;
  return (
    <Panel
      title="Recommendation"
      labels={["Simulated"]}
      note="Computed from the simulated twin. Nothing is sent to anyone"
      className="decision"
    >
      {recommendation ? (
        <div className="proposal" data-testid="recommendation">
          <div className="scroll">
            <h3>{recommendation.headline}</h3>
            <p className="meta">Raised {stamp(recommendation.clock)}</p>
            <ol className="steps">
              {recommendation.interventions.map((step) => (
                <li key={step.kind}>
                  <strong>{step.title}</strong>
                  <span>{step.detail}</span>
                </li>
              ))}
            </ol>
            {recommendation.note_source !== "template" && (
              <p className="note">{recommendation.note}</p>
            )}
            {recommendation.advisories.length > 0 && (
              <p className="meta">
                Related sample advisories:{" "}
                {recommendation.advisories.map((a) => a.title).join("; ")}
              </p>
            )}
          </div>
          <button className="primary" onClick={() => props.onApprove(recommendation.id)}>
            Approve plan
          </button>
        </div>
      ) : (
        <p className="empty">
          {status.plan_approved
            ? "Plan approved. A new recommendation appears if conditions change."
            : "No recommendation yet."}
        </p>
      )}
    </Panel>
  );
}
