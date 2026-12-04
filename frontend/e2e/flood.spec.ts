import { expect, test, type APIRequestContext } from "@playwright/test";

import type { Snapshot } from "../src/contract/types";

const VERIFIED = "citizen report, verified by coordinator";

async function state(request: APIRequestContext): Promise<Snapshot> {
  return (await (await request.get("/api/state")).json()) as Snapshot;
}

const occupied = (s: Snapshot) => new Map(s.hospitals.map((h) => [h.id, h.occupied_beds + h.occupied_icu]));
const places = (s: Snapshot) => s.ambulances.map((a) => `${a.lon},${a.lat}`).join(" ");
const closures = (s: Snapshot) => s.events.filter((e) => e.kind === "road_closed");

test("flood replay, citizen report, approval, drafts and live weather", async ({ page, request }) => {
  await page.goto("/?basemap=offline");
  const run = page.getByRole("button", { name: "Run flood scenario" });
  await expect(run).toBeVisible();
  // The map is loaded on demand; wait for it so a first-run reload cannot swallow the click.
  await expect(page.getByText("Offline basemap drawn from cached roads")).toBeVisible();
  const calm = await state(request);

  await run.click();
  await expect.poll(async () => (await state(request)).status.running).toBe(true);
  await page.getByRole("combobox").selectOption("60");

  await test.step("ambulances move, a hospital fills, a flood point closes", async () => {
    await expect.poll(async () => places(await state(request))).not.toBe(places(calm));
    const before = occupied(calm);
    await expect
      .poll(async () => [...occupied(await state(request))].some(([id, n]) => n > before.get(id)!))
      .toBe(true);
    await expect(page.getByTestId("closed-points")).not.toHaveText(/^0 /);
    await expect(page.getByTestId("recommendation")).toBeVisible();
  });

  await test.step("a Kannada report changes nothing until it is verified", async () => {
    await page.getByRole("button", { name: "Pause" }).click();
    await expect.poll(async () => (await state(request)).status.running).toBe(false);
    const paused = await state(request);
    await page.getByRole("button", { name: /^Reports/ }).click();
    await page.getByTestId("sample-S2").click();
    await expect(page.getByTestId("report")).toContainText("Unverified");
    await expect(page.getByTestId("report").locator('[lang="kn"]').first()).toBeVisible();
    const unverified = await state(request);
    expect(unverified.reports[0].status).toBe("pending");
    expect(unverified.routes).toEqual(paused.routes);
    expect(closures(unverified)).toHaveLength(closures(paused).length);

    await page.getByRole("button", { name: "Verify road" }).click();
    await expect(page.getByTestId("report")).toContainText("Verified, road closed");
    const verified = await state(request);
    expect(closures(verified).at(-1)!.message).toContain(VERIFIED);
  });

  await test.step("approving the plan produces both kinds of draft", async () => {
    await page.getByRole("button", { name: "Approve plan" }).click();
    await expect.poll(async () => (await state(request)).status.plan_approved).toBe(true);
    await page.getByRole("button", { name: "Play" }).click();
    await page.getByRole("button", { name: "Drafts", exact: true }).click();
    await expect(page.getByText("Draft only. Nothing is sent.").first()).toBeVisible();
    await expect(page.getByTestId("draft-hospital").first()).toContainText("pre-alert");
    await page.getByRole("tab", { name: "Traffic police" }).click();
    await expect(page.getByTestId("draft-police").first()).toContainText("corridor request");
  });

  await test.step("a hospital opens its emergency room", async () => {
    await page.getByRole("button", { name: "Hospitals", exact: true }).click();
    await page.getByRole("button", { name: "Open emergency room of St. John's" }).click();
    await expect(page.getByTestId("er-bed")).toHaveCount(54);
    await expect(page.getByTestId("er-waiting")).toContainText("Waiting:");
    await page.getByRole("button", { name: "Close emergency room" }).click();
    await expect(page.getByTestId("er-bed")).toHaveCount(0);
  });

  await test.step("live mode and labelled what-if rain", async () => {
    await page.getByRole("button", { name: "Weather", exact: true }).click();
    await page.getByRole("button", { name: "Live now" }).click();
    await expect(page.getByTestId("no-impact")).toBeVisible();
    await page.getByRole("button", { name: "Extreme rain" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Simulated what-if" })).toBeVisible();
    await expect(page.getByTestId("closed-points")).not.toHaveText(/^0 /);
    await page.getByRole("button", { name: "Reset to live" }).click();
    await expect(page.getByTestId("closed-points")).toHaveText(/^0 /);
  });
});
