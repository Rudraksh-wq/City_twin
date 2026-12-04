import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  // The root .env holds the VITE_ variables; only that prefix reaches the browser.
  envDir: "..",
  plugins: [react()],
  // Bundle the lazily loaded map libraries up front, so a first run never reloads the page.
  optimizeDeps: {
    include: ["maplibre-gl", "@deck.gl/core", "@deck.gl/layers", "@deck.gl/mapbox", "lucide-react"],
  },
  server: {
    port: 5173,
    strictPort: true,
    // `make demo` sets this so a phone on the same Wi-Fi can open the Driver view.
    host: process.env.CITYCARE_LAN ? true : undefined,
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/ws": { target: "ws://127.0.0.1:8000", ws: true },
    },
  },
  test: { environment: "jsdom", include: ["src/**/*.test.{ts,tsx}"] },
});
