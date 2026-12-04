import type {
  Ack,
  ChangeRequest,
  CrewStep,
  DriverPlan,
  Health,
  LiveRoute,
  Preset,
  Report,
  Speed,
  Weather,
} from "./contract/types";

const API_URL: string = import.meta.env.VITE_API_URL ?? "";

export function socketUrl(): string {
  const configured: string | undefined = import.meta.env.VITE_WS_URL;
  if (configured) return configured;
  const scheme = window.location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${window.location.host}/ws`;
}

export const sourcesUrl = `${API_URL}/api/sources`;

export async function fetchHealth(): Promise<Health | null> {
  try {
    const response = await fetch(`${API_URL}/api/health`);
    return response.ok ? ((await response.json()) as Health) : null;
  } catch {
    return null;
  }
}

export async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_URL}${path}`);
  if (!response.ok) throw new Error(`${path} returned ${response.status}`);
  return (await response.json()) as T;
}

async function post<T = Ack>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    const detail = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(detail?.detail ?? `Request failed (${response.status})`);
  }
  return (await response.json()) as T;
}

export const actions = {
  run: () => post("/api/sim/run", { scenario: "sept_2022" }),
  demo: () => post("/api/sim/run", { scenario: "sept_2022", scripted: true }),
  start: () => post("/api/sim/start"),
  pause: () => post("/api/sim/pause"),
  reset: () => post("/api/sim/reset"),
  speed: (speed: Speed) => post("/api/sim/speed", { speed }),
  approve: (id: string) => post(`/api/recommendations/${id}/approve`),
  report: (text: string) => post<Report>("/api/reports", { text, channel: "app" }),
  locate: (id: string, lon: number, lat: number) =>
    post<Report>(`/api/reports/${id}/locate`, { lon, lat }),
  verify: (id: string, candidate: string, effect: "close" | "slow") =>
    post<Report>(`/api/reports/${id}/verify`, { candidate_id: candidate, effect }),
  mode: (mode: Weather["mode"]) => post<Weather>("/api/weather/mode", { mode }),
  whatIf: (preset: Preset) => post<Weather>("/api/weather/what-if", { preset }),
  resetWhatIf: () => post<Weather>("/api/weather/what-if/reset"),
  reject: (id: string) => post<Report>(`/api/reports/${id}/reject`),
  crewStatus: (unit: string, status: CrewStep) =>
    post<DriverPlan>(`/api/driver/${unit}/status`, { status }),
  crewAccept: (unit: string, hospital: string) =>
    post<DriverPlan>(`/api/driver/${unit}/accept`, { hospital_id: hospital }),
  floodAhead: (unit: string) => post<DriverPlan>(`/api/driver/${unit}/flood-ahead`),
  crewRequest: (unit: string, hospital: string) =>
    post<ChangeRequest>(`/api/driver/${unit}/request`, { hospital_id: hospital }),
  decideRequest: (id: string, approve: boolean) =>
    post<ChangeRequest>(`/api/driver/requests/${id}`, { approve }),
  live: (lon: number, lat: number, hospital: string | null) =>
    post<LiveRoute>("/api/driver-live", { lon, lat, hospital_id: hospital }),
};
