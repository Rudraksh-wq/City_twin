import type { ReactNode } from "react";

export type Provenance = "Real" | "Estimated" | "Simulated";

export function Panel(props: {
  title: string;
  labels: Provenance[];
  note?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel ${props.className ?? ""}`} aria-label={props.title}>
      <header className="panel-head">
        <h2>{props.title}</h2>
        <span className="tags" title={props.note}>
          {props.labels.map((label) => (
            <span key={label} className="tag">
              {label}
            </span>
          ))}
        </span>
      </header>
      {props.children}
    </section>
  );
}
