import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "./App";

class SilentSocket {
  onmessage = null;
  onclose = null;
  close() {}
}

const health = (status: string) => ({ ok: true, json: () => Promise.resolve({ status }) });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("opens the dashboard once the backend is ready", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(health("ok")));
  vi.stubGlobal("WebSocket", SilentSocket);
  render(<App />);
  expect(await screen.findByText("Connecting to the live twin")).toBeTruthy();
});

test("shows a loading state while the twin is built", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(health("loading")));
  render(<App />);
  expect(await screen.findByText("Loading roads, hospitals and flood points")).toBeTruthy();
});

test("shows an error when the backend is down", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toContain("not reachable");
});
