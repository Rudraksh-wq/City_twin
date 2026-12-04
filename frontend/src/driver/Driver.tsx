import {
  ArrowUp,
  ArrowUpLeft,
  ArrowUpRight,
  CornerUpLeft,
  CornerUpRight,
  Flag,
  type LucideIcon,
  RotateCw,
  Undo2,
} from "lucide-react";
import { useCallback, useEffect, useState, useSyncExternalStore } from "react";

import { actions, getJson, socketUrl } from "../api";
import type { CrewStep, DriverHospital, DriverPlan, DriverUnit } from "../contract/types";
import { connect } from "../live/connection";
import { percent } from "../panels/format";
import { PerfOverlay } from "../panels/PerfOverlay";
import { Tabs } from "../panels/Tabs";
import { DriverMap } from "./DriverMap";
import { clockTime, kilometres, minutes } from "./format";
import { hush, say } from "./speech";
import { DriverStore } from "./store";

const GPS_EVERY_MS = 3000;
const STEPS: [CrewStep, string][] = [
  ["available", "Available"],
  ["to_patient", "En route to patient"],
  ["patient_on_board", "Patient on board"],
  ["to_hospital", "En route to hospital"],
  ["arrived", "Arrived"],
  ["handed_over", "Handed over"],
];
const ICONS: Record<string, LucideIcon> = {
  depart: ArrowUp,
  straight: ArrowUp,
  slight_left: ArrowUpLeft,
  slight_right: ArrowUpRight,
  left: CornerUpLeft,
  sharp_left: CornerUpLeft,
  right: CornerUpRight,
  sharp_right: CornerUpRight,
  u_turn: Undo2,
  roundabout: RotateCw,
  arrive: Flag,
};

type Perform = (action: Promise<unknown>) => void;

export function Driver() {
  const unit = new URLSearchParams(window.location.search).get("unit");
  return unit ? <Screen unit={unit} /> : <Picker />;
}

function Picker() {
  const [units, setUnits] = useState<DriverUnit[]>([]);
  useEffect(() => {
    getJson<DriverUnit[]>("/api/driver/units")
      .then(setUnits)
      .catch(() => undefined);
  }, []);
  const keep = window.location.search.includes("basemap=offline") ? "&basemap=offline" : "";
  return (
    <main className="driver picker">
      <Tabs current="driver" />
      <h2>Choose your ambulance</h2>
      <ul>
        {units.map((u) => (
          <li key={u.id}>
            <a className="big-button" href={`/driver?unit=${u.id}${keep}`}>
              {u.id}
              <span className="meta">{u.status.replaceAll("_", " ")}</span>
            </a>
          </li>
        ))}
      </ul>
      <p className="meta">Simulated ambulances. Not for real emergency use.</p>
    </main>
  );
}

/** Routes the device's own position. Returns why it cannot, if it cannot. */
function useGps(store: DriverStore, on: boolean, hospital: string | null): string | null {
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    if (!on) return;
    let last = 0;
    let stopped = false;
    const watch = navigator.geolocation.watchPosition(
      ({ coords }) => {
        if (Date.now() - last < GPS_EVERY_MS) return;
        last = Date.now();
        actions
          .live(coords.longitude, coords.latitude, hospital)
          .then((found) => {
            if (stopped) return;
            setProblem(found.message);
            if (found.plan && found.drive) {
              store.setPlan(found.plan);
              store.setDrive(found.drive, performance.now());
            }
          })
          .catch((error: Error) => setProblem(error.message));
      },
      (error) => setProblem(`Position not available: ${error.message}`),
      { enableHighAccuracy: true },
    );
    return () => {
      stopped = true;
      navigator.geolocation.clearWatch(watch);
      setProblem(null);
    };
  }, [store, on, hospital]);
  return problem;
}

const gpsBlocked = () =>
  window.isSecureContext && "geolocation" in navigator
    ? null
    : "Real GPS needs a secure page. It works at localhost on this laptop. A phone on Wi-Fi " +
      "would need HTTPS, which is not set up.";

function Screen({ unit }: { unit: string }) {
  const [store] = useState(() => new DriverStore());
  const view = useSyncExternalStore(store.subscribe, store.getView);
  const [problem, setProblem] = useState<string | null>(null);
  const [voice, setVoice] = useState(false);
  const [gps, setGps] = useState(false);
  const [target, setTarget] = useState<string | null>(null); // hospital chosen in GPS mode
  const [info, setInfo] = useState(false);
  const gpsProblem = useGps(store, gps, target);

  // Leaving GPS mode reconnects, so the simulated view comes back whole.
  useEffect(() => {
    store.live = gps;
    return connect(`${socketUrl()}?driver=${encodeURIComponent(unit)}`, store);
  }, [store, unit, gps]);

  const { plan, drive } = view;
  const spoken = plan?.alert?.text ?? "";
  useEffect(() => {
    if (voice && spoken) say(spoken);
  }, [voice, spoken]);
  useEffect(() => {
    if (voice && drive?.banner) say(drive.banner);
  }, [voice, drive?.next_index]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => hush, []);

  const perform = useCallback<Perform>((action) => {
    setProblem(null);
    action.catch((error: Error) => setProblem(error.message));
  }, []);

  if (!plan || !drive) {
    return (
      <main className="driver picker">
        <Tabs current="driver" />
        <p>Connecting to ambulance {unit}</p>
        {view.connection === "offline" && (
          <p role="alert">No connection. Retrying. Check the ambulance number.</p>
        )}
      </main>
    );
  }

  const next = drive.next_index != null ? plan.instructions[drive.next_index] : undefined;
  const Icon = ICONS[next?.kind ?? "depart"];
  const moving = drive.banner !== "";
  const ahead = plan.hazards.filter((h) => h.at_m >= drive.along_m);
  const blocked = gpsBlocked();

  return (
    <main className="driver">
      <header className="driver-bar">
        <Tabs current="driver" />
        <strong>{gps ? "Real GPS on estimated road speeds" : `Ambulance ${unit}`}</strong>
        <span className="tag">{gps ? "Estimated" : "Simulated"}</span>
        <span className={`connection ${view.connection}`} role="status">
          {view.connection === "live" ? "Connected" : "Reconnecting"}
        </span>
      </header>

      <section className="turn" data-testid="banner" aria-live="polite">
        <Icon size={40} aria-hidden />
        <div>
          <p className="turn-text">{moving ? drive.banner : plan.card.title}</p>
          <p className="turn-figures">
            {moving
              ? `${kilometres(drive.remaining_m)} left · ETA ${minutes(drive.eta_s)} min` +
                (drive.arrival_clock ? ` · arrive ${clockTime(drive.arrival_clock)}` : "")
              : "Not moving"}
          </p>
        </div>
      </section>
      {plan.alert && (
        <p className="reroute" role="alert" data-testid="reroute">
          {plan.alert.text} Adds {plan.alert.extra_minutes.toFixed(1)} min.
        </p>
      )}

      <div className="driver-body">
        <div className="driver-view">
          <DriverMap store={store} />
          {drive.road !== null || drive.speed_kmh !== null ? (
            <p className="road-chip">
              <strong>{drive.road ?? "Unnamed road"}</strong>
              {drive.speed_kmh !== null && ` · ${drive.speed_kmh} km/h`}
              <span className="meta">{drive.speed_label}</span>
            </p>
          ) : null}
        </div>

        <div className="driver-panel">
          <section className="now" data-testid="card">
            <h2>What to do now</h2>
            <p className="now-title">{plan.card.title}</p>
            <p>{plan.card.detail}</p>
          </section>

          {(problem || gpsProblem) && (
            <p className="problem" role="alert">
              {problem ?? gpsProblem}
            </p>
          )}

          {ahead.length > 0 && (
            <ul className="ahead" aria-label="Ahead">
              {ahead.map((h) => (
                <li key={h.name}>
                  Ahead {kilometres(h.at_m - drive.along_m)}: {h.name}{" "}
                  {h.kind === "slow" ? "slow" : h.kind === "closing" ? "closing" : "on flood watch"}
                </li>
              ))}
            </ul>
          )}

          {!gps && (
            <div className="steps-grid" aria-label="Job status">
              {STEPS.map(([step, label]) => (
                <button
                  key={step}
                  className={plan.allowed.includes(step) ? "primary" : ""}
                  aria-current={plan.reported === step}
                  disabled={!plan.allowed.includes(step)}
                  onClick={() => perform(actions.crewStatus(unit, step))}
                >
                  {label}
                </button>
              ))}
            </div>
          )}

          {!gps && (
            <button
              className="what-if"
              disabled={!moving}
              onClick={() => perform(actions.floodAhead(unit))}
            >
              Simulate flooding ahead
              <span className="tag">Simulated</span>
            </button>
          )}

          <HospitalList
            plan={plan}
            gps={gps}
            onAccept={(id) => (gps ? setTarget(id) : perform(actions.crewAccept(unit, id)))}
            onRequest={(id) => perform(actions.crewRequest(unit, id))}
          />

          <div className="driver-options">
            <button aria-pressed={voice} onClick={() => setVoice(!voice)}>
              Voice {voice ? "on" : "off"}
            </button>
            <button
              aria-pressed={gps}
              disabled={blocked !== null}
              onClick={() => {
                setTarget(null);
                setGps(!gps);
              }}
            >
              Real GPS {gps ? "on" : "off"}
            </button>
            <button aria-pressed={info} onClick={() => setInfo(!info)}>
              About this screen
            </button>
          </div>
          {blocked && <p className="meta">{blocked}</p>}
          {info && (
            <p className="meta" data-testid="about">
              A demonstration, not certified navigation and not for real emergency use. Roads and
              hospital locations are real. Ambulances, occupancy and flooding are simulated, and
              travel times use estimated road speeds.
            </p>
          )}
        </div>
      </div>
      {import.meta.env.DEV && <PerfOverlay store={store} />}
    </main>
  );
}

function HospitalList(props: {
  plan: DriverPlan;
  gps: boolean;
  onAccept: (id: string) => void;
  onRequest: (id: string) => void;
}) {
  const { plan, gps } = props;
  const going = plan.destination.hospital_id;
  const request = plan.request;
  const recommended = (h: DriverHospital) => h.id === plan.recommended_id;
  const ordered = [...plan.hospitals].sort((a, b) => Number(recommended(b)) - Number(recommended(a)));
  return (
    <section aria-label="Hospitals">
      <h2>
        Hospitals <span className="tag">Simulated occupancy</span>
      </h2>
      {request && (
        <p className="meta" role="status">
          {request.status === "open"
            ? `Request sent to the dispatcher: ${request.hospital_name}`
            : `Dispatcher ${request.status} ${request.hospital_name}`}
        </p>
      )}
      <ul className="choices">
        {ordered.map((h) => (
          <li
            key={h.id}
            className={`choice ${h.level} ${recommended(h) ? "recommended" : ""}`}
            data-testid="driver-hospital"
          >
            <p className="choice-name">
              {h.name}
              {h.id === going && <span className="tag">Destination</span>}
            </p>
            <p className="choice-figures">
              ETA {minutes(h.eta_s)} min · {kilometres(h.distance_m)} · {percent(h.occupancy)} full
              {h.icu_occupancy !== null && ` · ICU ${percent(h.icu_occupancy)}`}
            </p>
            {recommended(h) && <p>Recommended: {plan.reason}</p>}
            {h.flags.map((flag) => (
              <p key={flag} className="flag">
                {flag}
              </p>
            ))}
            {gps ? (
              h.id !== going && <button onClick={() => props.onAccept(h.id)}>Route here</button>
            ) : plan.needs_hospital && h.id !== going ? (
              recommended(h) ? (
                <button className="primary" onClick={() => props.onAccept(h.id)}>
                  Accept
                </button>
              ) : (
                <button onClick={() => props.onRequest(h.id)}>Request change</button>
              )
            ) : null}
            {!gps && plan.needs_hospital && h.id === going && recommended(h) && (
              <button className="primary" onClick={() => props.onAccept(h.id)}>
                Accept
              </button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
