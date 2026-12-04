import { lazy, Suspense, useCallback, useEffect, useState, useSyncExternalStore } from "react";

import { actions, fetchHealth, socketUrl } from "./api";
import { connect } from "./live/connection";
import { LiveStore } from "./live/store";
import { Controls } from "./panels/Controls";
import { Decision } from "./panels/Decision";
import { DraftsPanel } from "./panels/DraftsPanel";
import { Feed } from "./panels/Feed";
import { Header } from "./panels/Header";
import { Hospitals } from "./panels/Hospitals";
import { ImpactPanel } from "./panels/ImpactPanel";
import { PerfOverlay } from "./panels/PerfOverlay";
import { Reports } from "./panels/Reports";
import { WeatherPanel } from "./panels/WeatherPanel";

const MapView = lazy(() => import("./map/MapView").then((m) => ({ default: m.MapView })));
const RETRY_MS = 700;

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
  const [tab, setTab] = useState<"hospitals" | "reports" | "weather">("hospitals");

  useEffect(() => connect(socketUrl(), store), [store]);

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
              ` (${view.reports.filter((r) => r.status === "pending").length} new)`}
          </button>
          <button aria-pressed={tab === "weather"} onClick={() => setTab("weather")}>
            Weather
          </button>
        </nav>
        {tab === "weather" ? (
          <WeatherPanel view={view} perform={perform} />
        ) : tab === "hospitals" ? (
          <Hospitals hospitals={view.hospitals} />
        ) : (
          <Reports view={view} store={store} perform={perform} />
        )}
      </div>
      <Suspense fallback={<section className="map empty">Loading map</section>}>
        <MapView store={store} />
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
        {view.status.plan_approved && view.drafts && <DraftsPanel drafts={view.drafts} />}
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
  if (backend === "up") return <Dashboard />;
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
