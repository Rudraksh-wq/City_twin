// A headed browser that keeps the scripted demo playing, for scripts/bench_tick.py.
// usage: node browser.mjs <seconds> [driver unit, opened in a second window and measured too]
import { chromium } from "@playwright/test";

const seconds = Number(process.argv[2] ?? 300);
const browser = await chromium.launch({
  channel: "chromium",
  headless: false,
  args: [
    "--use-angle=d3d11",
    "--enable-gpu",
    "--ignore-gpu-blocklist",
    "--window-size=1456,990",
    // Neither window is slowed for being behind the other.
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
  ],
});
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const errors = [];
page.on("pageerror", (e) => errors.push(String(e).slice(0, 200)));
await page.goto("http://localhost:5173/?demo=1");
await page.getByTestId("scripted").waitFor({ timeout: 60_000 });

const renderer = await page.evaluate(() => {
  const gl = document.createElement("canvas").getContext("webgl2");
  const info = gl?.getExtension("WEBGL_debug_renderer_info");
  return info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : "unknown";
});
const record = (target) =>
  target.evaluate(() => {
    window.__frames = [];
    let last = performance.now();
    const frame = (now) => {
      window.__frames.push(now - last);
      last = now;
      requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  });
const unit = process.argv[3];
let driver;
if (unit) {
  const phone = await browser.newContext({ viewport: { width: 390, height: 844 } });
  driver = await phone.newPage();
  driver.on("pageerror", (e) => errors.push(String(e).slice(0, 200)));
  await driver.goto(`http://localhost:5173/driver?unit=${unit}`);
  await driver.getByTestId("banner").waitFor({ timeout: 60_000 });
  await record(driver);
}
await record(page);

const end = Date.now() + seconds * 1000;
let runs = 1;
while (Date.now() < end) {
  await page.waitForTimeout(2000);
  if (await page.getByText("Replay finished").isVisible()) {
    await page.getByRole("button", { name: "Run scripted demo" }).click();
    runs += 1;
    await page.waitForTimeout(3000);
  }
}
async function summary(target) {
  const frames = await target.evaluate(() => window.__frames);
  frames.sort((a, b) => a - b);
  const at = (q) =>
    Number(frames[Math.min(frames.length - 1, Math.floor(q * frames.length))].toFixed(1));
  const total = frames.reduce((sum, ms) => sum + ms, 0);
  return {
    frames: frames.length,
    fps: Number(((frames.length * 1000) / total).toFixed(1)),
    frame_ms: { p50: at(0.5), p95: at(0.95), p99: at(0.99), max: at(1) },
    frames_over_50ms: frames.filter((ms) => ms > 50).length,
  };
}
console.log(
  JSON.stringify({
    renderer,
    runs,
    errors,
    ...(await summary(page)),
    ...(driver ? { driver: await summary(driver) } : {}),
  }),
);
await browser.close();
