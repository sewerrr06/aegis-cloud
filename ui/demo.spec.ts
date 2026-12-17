import { test, expect } from "@playwright/test";
const url = "http://127.0.0.1:8765";
test("outage and history", async ({ page }) => {
  page.on("pageerror", (e) => console.error(e));
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url);
  await expect(
    page.getByText("main-postgres", { exact: true }).first(),
  ).toBeVisible();
  await expect(page.locator(".react-flow__node")).toHaveCount(11);
  await page.screenshot({ path: "../output/playwright/topology.png" });
  await page.getByText("Simulate failure").click();
  await expect(page.getByText("Reset simulation")).toBeVisible();
  await expect(page.locator("aside")).toContainText("checkout-api");
  await expect(page.locator("aside")).not.toContainText("payments-api");
  await page.getByLabel("Snapshot", { exact: true }).fill("15");
  await expect(page.locator("aside")).toContainText("payments-api");
  await expect(
    page.locator(".react-flow__node").filter({ hasText: "Unavailable" }),
  ).toHaveCount(6);
  await page.screenshot({ path: "../output/playwright/outage.png" });
  await page.getByText("Reset simulation").click();
  await page.getByText("Physical", { exact: true }).click();
  await expect(page.locator(".react-flow__node")).toHaveCount(53);
  await page.getByText("Changes", { exact: true }).click();
  await page.getByLabel("Next", { exact: true }).click();
  await expect(page.getByText(/Added depends_on → payments-db/)).toBeVisible();
});
test("owner scans, imports and returns to demo", async ({ page }) => {
  await page.goto(url);
  await page.getByText("Settings", { exact: true }).click();
  await page.getByPlaceholder("Workspace ID").fill("qa-" + Date.now());
  await page.getByPlaceholder(/Password/).fill("private-" + Math.random());
  await page.getByRole("checkbox").check();
  await page.getByText("Continue", { exact: true }).click();
  await page.getByText("Topology", { exact: true }).waitFor();
  await expect(page.getByText(/^qa-/)).toBeVisible();
  await page.getByText("Settings", { exact: true }).click();
  await page.getByText(/Scan demo/).click();
  await expect(page.getByText(/Replay Nov 30 · #31/).last()).toBeVisible();
  await page.getByText("Settings", { exact: true }).click();
  await page.getByText("Import as new snapshot").click();
  await expect(page.getByText(/Added depends_on → catalog-db/)).toBeVisible();
  await page.getByText("Settings", { exact: true }).click();
  await page.getByText("Sign out").click();
  await expect(page.getByText("Demo workspace")).toBeVisible();
});
