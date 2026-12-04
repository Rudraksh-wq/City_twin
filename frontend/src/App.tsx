import { useEffect, useState } from "react";
import { fetchHealth } from "./api";

type Backend = "checking" | "up" | "down";

export function App() {
  const [backend, setBackend] = useState<Backend>("checking");

  useEffect(() => {
    void fetchHealth().then((ok) => setBackend(ok ? "up" : "down"));
  }, []);

  return (
    <main className="status">
      <h1>CityCare Twin BLR</h1>
      {backend === "checking" && <p>Checking backend</p>}
      {backend === "up" && <p>Backend connected</p>}
      {backend === "down" && (
        <p role="alert">Backend is not reachable. Start it with npm run dev, then reload.</p>
      )}
    </main>
  );
}
