import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";

import { modelCardFixture, performanceFixture } from "@/test/fixtures";
import { renderRoute } from "@/test/render";
import { api, errorEnvelope, server } from "@/test/server";

beforeAll(async () => {
  await Promise.all([import("./PerformancePage"), import("./ModelInfoPage")]);
});

describe("Model Performance page", () => {
  it("shows the validation metrics with their intervals and scope", async () => {
    renderRoute("/performance");
    expect(await screen.findByText(/evaluated on the/)).toBeInTheDocument();
    expect(screen.getByText(/200 machines, 20 failures \(10.0%\)/)).toBeInTheDocument();
    expect(screen.getByText("no")).toBeInTheDocument(); // test set used
    const metrics = screen.getByRole("region", { name: "Validation metrics" });
    expect(within(metrics).getByText("95% CI 0.550–0.660")).toBeInTheDocument();
    expect(within(metrics).getAllByText("No bootstrap interval").length).toBeGreaterThan(0);
    expect(
      within(metrics).getByText("Constant predictor: 0.0900 (lower is better)"),
    ).toBeInTheDocument();
  });

  it("renders the confusion matrix and error summary from the report", async () => {
    renderRoute("/performance");
    const matrix = await screen.findByRole("table", { name: /Confusion matrix/ });
    const cells = within(matrix)
      .getAllByRole("cell")
      .map((c) => c.textContent);
    expect(cells.join("|")).toContain("160true negatives · 88.9% of row");
    expect(cells.join("|")).toContain("6missed failures · 30.0% of row");
    expect(screen.getByText(/real failures\s+were missed/)).toBeInTheDocument();
    expect(screen.getByText("Missed failures by failure mode: TWF 4, PWF 2.")).toBeInTheDocument();
  });

  it("describes curves, threshold sweep and calibration honestly", async () => {
    renderRoute("/performance");
    expect(await screen.findByText("ROC curve with 3 points, AUC 0.900.")).toBeInTheDocument();
    expect(screen.getByText(/Precision-recall curve with 2 points/)).toBeInTheDocument();
    const sweep = screen.getByRole("table", { name: "Metrics by decision threshold" });
    const current = within(sweep).getByText("in use").closest("tr")!;
    expect(current).toHaveAttribute("aria-current", "true");
    expect(current.textContent).toContain("0.50");
    expect(screen.getByText(/the score over-estimates the risk/)).toBeInTheDocument();
    expect(screen.getByText("0.000–0.300")).toBeInTheDocument();
  });

  it("compares models and marks the loaded configuration", async () => {
    renderRoute("/performance");
    const table = await screen.findByRole("table", { name: /Model comparison/ });
    const loaded = await within(table).findByText("loaded");
    expect(loaded.closest("tr")!.textContent).toContain("Random Forest + physics features");
    expect(within(table).getByText("0.600 ± 0.030")).toBeInTheDocument();
    expect(within(table).getAllByText("—").length).toBeGreaterThan(0);
    await userEvent.click(screen.getByRole("radio", { name: "ROC-AUC" }));
    expect(screen.getByRole("radio", { name: "ROC-AUC" })).toHaveAttribute("aria-checked", "true");
    const study = screen.getByRole("table", { name: "Evaluation study models" });
    expect(within(study).getByText("Dummy (most_frequent)")).toBeInTheDocument();
    expect(screen.getByText("-0.150 to -0.050")).toBeInTheDocument();
    expect(screen.getByText(/Random Forest C1 \+ physics features: 0.70/)).toBeInTheDocument();
  });

  it("says when a section is missing instead of inventing it", async () => {
    server.use(
      http.get(api("/model/performance"), () =>
        HttpResponse.json({
          ...performanceFixture,
          curves: null,
          threshold_sweep: null,
          calibration: null,
          comparison: null,
          study: null,
          bootstrap: null,
        }),
      ),
    );
    renderRoute("/performance");
    expect(
      await screen.findByText(/The ROC curve is not part of this model bundle/),
    ).toBeInTheDocument();
    // ROC, PR, threshold sweep, calibration, comparison, study
    expect(screen.getAllByText("Not available")).toHaveLength(6);
  });

  it("explains a model that is not ready", async () => {
    server.use(
      http.get(api("/model/performance"), () =>
        errorEnvelope(503, "model_not_ready", "The model is not loaded."),
      ),
    );
    renderRoute("/performance");
    expect(await screen.findByText("Model not ready")).toBeInTheDocument();
  });
});

describe("Model Information page", () => {
  it("shows the registry, DVC and MLflow identifiers of a registered release", async () => {
    server.use(
      http.get(api("/model-card"), () =>
        HttpResponse.json({
          ...modelCardFixture,
          model_version: "v1",
          model_version_source: "registry",
          traceability: {
            ...modelCardFixture.traceability,
            dvc_hash: "e56f12fd07a3d5a03afd3fb87c0145bc",
            mlflow_run_id: "b6e5eb93fd2c40d592217c81eba7a86a",
            registered_model: "maintenanceops-failure-classifier",
            registry_version: "1",
          },
        }),
      ),
    );
    renderRoute("/model");
    const trace = await screen.findByRole("region", { name: "Traceability" });
    expect(within(trace).getByText("e56f12fd07a3d5a03afd3fb87c0145bc")).toBeInTheDocument();
    expect(within(trace).getByText("b6e5eb93fd2c40d592217c81eba7a86a")).toBeInTheDocument();
    expect(
      within(trace).getByText("maintenanceops-failure-classifier, version 1"),
    ).toBeInTheDocument();
    expect(within(trace).queryByText("Not recorded for this artifact")).not.toBeInTheDocument();
  });

  it("shows the Model Card of the loaded model", async () => {
    renderRoute("/model");
    const identity = await screen.findByRole("region", { name: "Identity" });
    expect(within(identity).getByText("C1-test")).toBeInTheDocument();
    expect(
      within(identity).getByText("Derived from the artifact SHA-256 (not registered)"),
    ).toBeInTheDocument();
    expect(
      within(identity).getByText("No: the risk score is not a probability"),
    ).toBeInTheDocument();
    const trace = screen.getByRole("region", { name: "Traceability" });
    expect(within(trace).getByText("c".repeat(40))).toBeInTheDocument();
    expect(within(trace).getAllByText("Not recorded for this artifact")).toHaveLength(2);
    expect(within(trace).getByText("Not a registered release")).toBeInTheDocument();
    expect(screen.getByText("temp_diff, power_w, strain")).toBeInTheDocument();
    expect(screen.getByText("Synthetic data.")).toBeInTheDocument();
    expect(screen.getByText("No promotion policy in this bundle.")).toBeInTheDocument();
    const versions = screen.getByRole("region", { name: "Versions" });
    expect(await within(versions).findByText("4 predictions")).toBeInTheDocument();
    expect(within(versions).getByText("loaded")).toBeInTheDocument();
  });

  it("shows the promotion policy, registry source and runtime when present", async () => {
    server.use(
      http.get(api("/model-card"), () =>
        HttpResponse.json({
          ...modelCardFixture,
          model_version_source: "registry",
          traceability: {
            ...modelCardFixture.traceability,
            git_dirty: true,
            dvc_hash: "e".repeat(32),
            mlflow_run_id: "run123",
          },
          runtime: { python_version: "3.12.10", library_versions: { "scikit-learn": "1.10.0" } },
          promotion_policy: {
            policy_version: 1,
            status: "frozen",
            frozen_on: "2026-12-17",
            absolute_thresholds: { f1_macro: 0.7 },
            non_regression_tolerance: { f1_macro: 0.01 },
          },
        }),
      ),
      http.get(api("/predictions/stats"), () =>
        HttpResponse.json({
          days: 365,
          by_model_version: [],
          total: 0,
          failure_risk: 0,
          failure_risk_share: null,
          mean_risk_score: null,
          out_of_range: 0,
          first_at: null,
          last_at: null,
          by_product_type: {},
          daily: [],
          latency: null,
        }),
      ),
    );
    renderRoute("/model");
    expect(await screen.findByText("Model registry")).toBeInTheDocument();
    expect(screen.getByText(`${"c".repeat(40)} (uncommitted changes)`)).toBeInTheDocument();
    expect(screen.getByText("run123")).toBeInTheDocument();
    expect(screen.getByText("v1 (frozen)")).toBeInTheDocument();
    expect(screen.getByText("0.01")).toBeInTheDocument();
    expect(screen.getByText("3.12.10")).toBeInTheDocument();
    expect(await screen.findByText("No prediction stored yet.")).toBeInTheDocument();
  });
});
