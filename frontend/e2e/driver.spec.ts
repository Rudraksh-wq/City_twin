import { devices, expect, test, type APIRequestContext, type Page } from "@playwright/test";

import type { DriverPlan, DriverUnit, Health } from "../src/contract/types";

const json = async <T>(request: APIRequestContext, path: string) =>
  (await (await request.get(path)).json()) as T;

/** Starts the flood scenario and pauses as soon as an ambulance has a useful way to go. */
async function ambulanceOnTheRoad(request: APIRequestContext): Promise<string> {
  await expect.poll(async () => (await json<Health>(request, "/api/health")).status).toBe("ok");
  await request.post("/api/sim/run", { data: { scenario: "sept_2022", scripted: false } });
  let found = "";
  await expect
    .poll(
      async () => {
        for (const unit of await json<DriverUnit[]>(request, "/api/driver/units")) {
          if (unit.status !== "to_incident") continue;
          const plan = await json<DriverPlan>(request, `/api/driver/${unit.id}`);
          if (plan.total_m > 1200) found = unit.id;
        }
        if (found) await request.post("/api/sim/pause");
        return found;
      },
      { intervals: [200] },
    )
    .not.toBe("");
  return found;
}

async function playUntil(page: Page, request: APIRequestContext, button: string) {
  await request.post("/api/sim/start");
  await expect(page.getByRole("button", { name: button, exact: true })).toBeEnabled();
  await request.post("/api/sim/pause"); // so the next presses cannot race the ambulance
}

// Skipped on the project owner's instruction before it had passed from start to end.
test.skip("a driver follows a job on a phone and the dispatcher sees it", async ({ browser, page }) => {
  const request = page.request;
  const unit = await ambulanceOnTheRoad(request);
  const phone = await browser.newContext({ ...devices["Pixel 7"], baseURL: "http://localhost:5173" });
  const driver = await phone.newPage();
  await page.goto("/?basemap=offline");
  await driver.goto(`/driver?unit=${unit}&basemap=offline`);
  const banner = driver.getByTestId("banner");
  const card = driver.getByTestId("card");
  const press = (name: string) => driver.getByRole("button", { name, exact: true }).click();
  const crew = page.getByTestId("crew").filter({ hasText: unit });

  await test.step("the screen shows the turn, the hospitals, the card and the buttons", async () => {
    await expect(banner).toContainText("left · ETA");
    await expect(card).toContainText("Go to the patient in");
    await expect(driver.getByTestId("driver-hospital").first()).toContainText("% full");
    await expect(driver.getByText("Recommended: Lowest ETA")).toBeVisible();
    await expect(driver.getByLabel("Job status").getByRole("button")).toHaveCount(6);
    await expect(driver.getByRole("button", { name: "Patient on board" })).toBeDisabled();
    await expect(driver.getByText("Offline basemap drawn from cached roads")).toBeVisible();
  });

  await test.step("flooding the road ahead reroutes", async () => {
    await driver.getByRole("button", { name: /Simulate flooding ahead/ }).click();
    await expect(driver.getByTestId("reroute")).toContainText("Road closed ahead:");
    await expect(driver.getByTestId("reroute")).toContainText("Rerouting. Adds");
    await expect(page.getByText("simulated what-if from the driver view").first()).toBeVisible();
  });

  await test.step("the job moves through its statuses on both screens", async () => {
    await press("En route to patient");
    await expect(crew).toContainText("en route to patient");
    await playUntil(driver, request, "Patient on board");
    await press("Patient on board");
    await expect(crew).toContainText("patient on board");
    await press("En route to hospital");
    await expect(crew).toContainText("en route to hospital");
    await expect(card).toContainText("Take the patient to");

    await test.step("a change of hospital waits for the dispatcher", async () => {
      await driver.getByRole("button", { name: "Request change" }).first().click();
      await expect(page.getByTestId("request")).toContainText(`${unit} asks to go to`);
      await page.getByRole("button", { name: "Decline" }).click();
      await expect(driver.getByText(/^Dispatcher declined/)).toBeVisible();
    });

    await playUntil(driver, request, "Arrived");
    await press("Arrived");
    await expect(crew).toContainText("arrived at hospital");
    await expect(card).toContainText("Hand over at the emergency entrance");
    await press("Handed over");
    await expect(crew).toContainText("patient handed over");
  });

  await phone.close();
});
