/**
 * Automated accessibility audit (axe-core) of every page once its data is loaded.
 * jsdom has no layout engine: colour contrast is not computed here (checked in the browser).
 */

import { screen } from "@testing-library/react";
import axe from "axe-core";

import { renderRoute } from "@/test/render";

beforeAll(async () => {
  await Promise.all([
    import("./DashboardPage"),
    import("./PredictionPage"),
    import("./HistoryPage"),
    import("./PerformancePage"),
    import("./ModelInfoPage"),
    import("./SystemHealthPage"),
  ]);
});

async function audit(container: HTMLElement) {
  const result = await axe.run(container, {
    rules: { "color-contrast": { enabled: false } },
    resultTypes: ["violations"],
  });
  return result.violations.map((v) => ({
    id: v.id,
    impact: v.impact,
    nodes: v.nodes.map((n) => n.target.join(" ")),
  }));
}

const PAGES: [string, string, string][] = [
  ["/", "Dashboard", "Latest predictions"],
  ["/predict", "Prediction", "Machine readings"],
  ["/history", "Prediction History", "Predictions"],
  ["/performance", "Model Performance", "Model comparison"],
  ["/model", "Model Information", "Traceability"],
  ["/system", "System Health", "Runtime"],
];

describe.each(PAGES)("accessibility of %s", (path, heading, region) => {
  it(`has no axe violations on ${heading}`, async () => {
    const { container } = renderRoute(path);
    expect(await screen.findByRole("heading", { name: heading, level: 1 })).toBeInTheDocument();
    await screen.findByRole("region", { name: region });
    // Let pending queries settle so the audited DOM is the loaded page.
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(await audit(container)).toEqual([]);
  });
});

it("the audit itself detects violations (sanity check)", async () => {
  const container = document.createElement("div");
  container.innerHTML = '<input type="text"><button></button>';
  document.body.appendChild(container);
  const ids = (await audit(container)).map((v) => v.id).sort();
  container.remove();
  expect(ids).toEqual(expect.arrayContaining(["button-name", "label"]));
});
