import type { EventItem } from "../contract/types";
import { Panel } from "./Panel";

export function Feed({ events }: { events: EventItem[] }) {
  return (
    <Panel title="Events" labels={["Simulated"]} className="feed">
      <ul className="scroll" aria-live="polite">
        {events.map((e) => (
          <li key={e.id} className={`event ${e.severity}`}>
            <time>{e.sim_time.slice(11, 16)}</time>
            <span>{e.message}</span>
          </li>
        ))}
        {events.length === 0 && <li className="empty">Nothing has happened yet.</li>}
      </ul>
    </Panel>
  );
}
