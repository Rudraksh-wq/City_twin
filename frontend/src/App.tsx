import { lazy, Suspense, useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";

import { actions, fetchHealth, socketUrl } from "./api";
import { Crews } from "./panels/Crews";
import { connect } from "./live/connection";
import { LiveStore } from "./live/store";
import { Controls } from "./panels/Controls";
import { Decision } from "./panels/Decision";
import { DraftsPanel } from "./panels/DraftsPanel";
import { ErView } from "./panels/ErView";
import { Feed } from "./panels/Feed";
import { Header } from "./panels/Header";
import { Hospitals } from "./panels/Hospitals";
import { ImpactPanel } from "./panels/ImpactPanel";
import { PerfOverlay } from "./panels/PerfOverlay";
import { Reports } from "./panels/Reports";
import { WeatherPanel } from "./panels/WeatherPanel";

const Driver = lazy(() => import("./driver/Driver").then((m) => ({ default: m.Driver })));
const MapView = lazy(() => import("./map/MapView").then((m) => ({ default: m.MapView })));
const RETRY_MS = 700;
const DEMO_DELAY_MS = 4000;
const REPORT_LINGER_MS = 5000;
const DRAFTS_LINGER_MS = 8000;

type Backend = "checking" | "loading" | "up" | "down";

function useBackend(): Backend {
  const [backend, setBackend] = useState<Backend>("checking");
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    const check = async () => {
      const health = await fetchHealth();
      if (stopped) return;
      const next = !health || health.status === "error" ? "down" : health.status;
      setBackend(next === "ok" ? "up" : next);
      if (next !== "ok") timer = setTimeout(check, RETRY_MS);
    };
    void check();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, []);
  return backend;
}

function Dashboard() {
  const [store] = useState(() => new LiveStore());
  const view = useSyncExternalStore(store.subscribe, store.getView);
  const [problem, setProblem] = useState<string | null>(null);
  const [tab, setTab] = useState<"hospitals" | "reports" | "weather" | "drafts">("hospitals");

  const [room, setRoom] = useState<string | null>(null); // hospital whose emergency room is open

  useEffect(() => connect(socketUrl(), store), [store]);

  // `make demo` opens the page with ?demo=1, which starts the scripted run once.
  useEffect(() => {
    if (!view.ready || !new URLSearchParams(window.location.search).has("demo")) return;
    const timer = setTimeout(() => {
      window.history.replaceState(null, "", window.location.pathname);
      actions.demo().catch((error: Error) => setProblem(error.message));
    }, DEMO_DELAY_MS);
    return () => clearTimeout(timer);
  }, [view.ready]);

  // During the scripted demo, show the report while it is being handled.
  const latest = view.reports[0];
  const scripted = view.status.scripted;
  useEffect(() => {
    if (!scripted || !latest) return;
    if (latest.status === "pending") {
      setTab("reports");
      store.select(latest.id);
      return;
    }
    const timer = setTimeout(
      () => setTab((t) => (t === "reports" ? "hospitals" : t)),
      REPORT_LINGER_MS,
    );
    return () => clearTimeout(timer);
  }, [scripted, latest?.id, latest?.status, store]); // eslint-disable-line react-hooks/exhaustive-deps

  // After each scripted approval, show the drafts it produced. Approvals already there when the
  // page opened are ignored.
  const approval = view.events.find((e) => e.kind === "plan_approved")?.id; // newest first
  const shown = useRef<number | undefined | null>(null);
  const leave = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => {
    if (!view.ready) return;
    const first = shown.current === null;
    if (!first && scripted && approval !== undefined && approval !== shown.current) {
      setTab("drafts");
      clearTimeout(leave.current);
      // Not cancelled by a reset, so the page never stays stuck on the drafts.
      leave.current = setTimeout(
        () => setTab((t) => (t === "drafts" ? "hospitals" : t)),
        DRAFTS_LINGER_MS,
      );
    }
    shown.current = approval;
  }, [view.ready, scripted, approval]);

  const perform = useCallback((action: Promise<unknown>) => {
    setProblem(null);
    action.catch((error: Error) => setProblem(error.message));
  }, []);

  if (!view.ready || !view.impact) {
    return (
      <main className="status">
        <h1>CityCare Twin BLR</h1>
        <p>Connecting to the live twin</p>
      </main>
    );
  }
  return (
    <div className="dashboard">
      <Header view={view} />
      <div className="sidebar">
        <nav className="tabs">
          <button aria-pressed={tab === "hospitals"} onClick={() => setTab("hospitals")}>
            Hospitals
          </button>
          <button aria-pressed={tab === "reports"} onClick={() => setTab("reports")}>
            Reports
            {view.reports.some((r) => r.status === "pending") &&
              ` (${view.reports.filter((r) => r.status === "pending").length})`}
          </button>
          <button aria-pressed={tab === "weather"} onClick={() => setTab("weather")}>
            Weather
          </button>
          <button aria-pressed={tab === "drafts"} onClick={() => setTab("drafts")}>
            Drafts
          </button>
        </nav>
        {tab === "drafts" ? (
          <DraftsPanel drafts={view.status.plan_approved ? view.drafts : null} />
        ) : tab === "weather" ? (
          <WeatherPanel view={view} perform={perform} />
        ) : tab === "hospitals" ? (
          <Hospitals hospitals={view.hospitals} onOpen={setRoom} />
        ) : (
          <Reports view={view} store={store} perform={perform} />
        )}
      </div>
      <Suspense fallback={<section className="map empty">Loading map</section>}>
        <MapView store={store} onHospital={setRoom}>
          {room && <ErView hospitalId={room} onClose={() => setRoom(null)} />}
        </MapView>
      </Suspense>
      <aside className="side">
        {problem && (
          <p className="problem" role="alert">
            {problem}
          </p>
        )}
        <Decision
          recommendation={view.recommendation}
          status={view.status}
          onApprove={(id) => perform(actions.approve(id))}
        />
        <Crews
          ambulances={view.ambulances}
          requests={view.requests}
          hospitals={view.hospitals}
          perform={perform}
        />
        <ImpactPanel impact={view.impact} status={view.status} />
        <Feed events={view.events} />
      </aside>
      <Controls view={view} perform={perform} />
      {import.meta.env.DEV && <PerfOverlay store={store} />}
    </div>
  );
}

export function App() {
  const backend = useBackend();
  if (backend === "up") {
    if (!window.location.pathname.startsWith("/driver")) return <Dashboard />;
    return (
      <Suspense fallback={<main className="status">Loading the driver view</main>}>
        <Driver />
      </Suspense>
    );
  }
  return (
    <main className="status">
      <h1>CityCare Twin BLR</h1>
      {backend === "checking" && <p>Checking backend</p>}
      {backend === "loading" && <p>Loading roads, hospitals and flood points</p>}
      {backend === "down" && (
        <p role="alert">Backend is not reachable. Start it with npm run dev. Retrying.</p>
      )}
    </main>
  );
}
