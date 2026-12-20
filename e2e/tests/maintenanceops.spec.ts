import { expect, test } from "@playwright/test";

test.describe("MaintenanceOps deployed application", () => {
  test("dashboard loads and reports an operational service", async ({ page }) => {
    await page.goto("/");

    await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
    await expect(page.getByText("Operational")).toBeVisible();
    await expect(page.getByRole("region", { name: "Loaded model" })).toBeVisible();
  });

  test("main navigation opens every application page", async ({ page }) => {
    const pages = [
      { link: "Prediction", path: "/predict" },
      { link: "Prediction History", path: "/history" },
      { link: "Model Performance", path: "/performance" },
      { link: "Model Information", path: "/model" },
      { link: "System Health", path: "/system" },
      { link: "Dashboard", path: "/" },
    ];

    await page.goto("/");
    const navigation = page.getByRole("navigation", { name: "Main" }).first();

    for (const target of pages) {
      await navigation.getByRole("link", { name: target.link, exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${target.path}$`));
      await expect(page.locator("main h1").first()).toBeVisible();
    }
  });

  test("invalid prediction is rejected in the browser", async ({ page }) => {
    await page.goto("/predict");
    await expect(page.getByRole("form", { name: "Prediction input" })).toBeVisible();

    await page.getByRole("button", { name: "Predict" }).click();

    await expect(page.getByText("Select a product quality variant.")).toBeVisible();
    await expect(page.getByText("Required.").first()).toBeVisible();
  });

  test("reference values produce and store a prediction", async ({ page }) => {
    await page.goto("/predict");
    await expect(page.getByRole("form", { name: "Prediction input" })).toBeVisible();

    await page.getByRole("button", { name: "Use reference values" }).click();
    await page.getByRole("button", { name: "Predict" }).click();

    const result = page.getByRole("region", { name: "Result" });
    await expect(result).toBeVisible();
    await expect(result.getByText(/Normal|Failure risk/)).toBeVisible();
    await expect(page.getByText(/Stored as #\d+/)).toBeVisible();
  });

  test("prediction history and CSV export are available", async ({ page }) => {
    await page.goto("/history");

    await expect(page.locator("main h1").first()).toBeVisible();
    const exportLink = page.getByRole("link", { name: "Export CSV" });
    await expect(exportLink).toBeVisible();
    await expect(exportLink).toHaveAttribute("href", /\/api\/predictions\/export/);
  });

  test("model performance and model information come from the loaded bundle", async ({ page }) => {
    await page.goto("/performance");
    await expect(page.getByRole("region", { name: "Validation metrics" })).toBeVisible();

    await page.goto("/model");
    await expect(page.getByRole("region", { name: "Identity" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Traceability" })).toBeVisible();
  });

  test("system health shows a live and ready service", async ({ page }) => {
    await page.goto("/system");

    await expect(page.getByRole("heading", { name: "System Health" })).toBeVisible();
    await expect(page.getByText("Alive")).toBeVisible();
    await expect(page.getByText(/Serving /)).toBeVisible();
  });

  test("API is reachable through the frontend proxy", async ({ request }) => {
    const health = await request.get("/api/health");
    expect(health.ok()).toBeTruthy();
    await expect(health.json()).resolves.toMatchObject({ status: "ok" });

    const ready = await request.get("/api/ready");
    expect(ready.ok()).toBeTruthy();

    const metrics = await request.get("/api/metrics");
    expect(metrics.ok()).toBeTruthy();
    expect(await metrics.text()).toContain("model_loaded 1.0");
  });
});
