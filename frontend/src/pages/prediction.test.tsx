import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";

import { recentFixture } from "@/test/fixtures";
import { renderRoute } from "@/test/render";
import { api, errorEnvelope, server } from "@/test/server";

beforeAll(async () => {
  await Promise.all([import("./PredictionPage"), import("./HistoryPage")]);
});

async function fill(values: Record<string, string>) {
  for (const [label, value] of Object.entries(values)) {
    const input = screen.getByLabelText(label);
    await userEvent.clear(input);
    if (value) await userEvent.type(input, value);
  }
}

describe("Prediction page", () => {
  it("validates every field on the client before calling the API", async () => {
    let calls = 0;
    server.use(
      http.post(api("/predict"), () => {
        calls += 1;
        return HttpResponse.json({});
      }),
    );
    renderRoute("/predict");
    await screen.findByRole("form", { name: "Prediction input" });
    await userEvent.click(screen.getByRole("button", { name: "Predict" }));
    expect(screen.getByText("Select a product quality variant.")).toBeInTheDocument();
    expect(screen.getAllByText("Required.")).toHaveLength(5);
    // Focus goes to the first invalid field in form order: the product variant.
    expect(screen.getByLabelText(/L · Low/)).toHaveFocus();
    expect(screen.getByLabelText("Air temperature")).toHaveAttribute("aria-invalid", "true");

    await userEvent.click(screen.getByLabelText(/M · Medium/));
    await fill({
      "Air temperature": "305",
      "Process temperature": "300",
      "Rotational speed": "abc",
      Torque: "200",
      "Tool wear": "10",
    });
    await userEvent.click(screen.getByRole("button", { name: "Predict" }));
    expect(
      screen.getByText("Process temperature must be greater than or equal to air temperature."),
    ).toBeInTheDocument();
    expect(screen.getByText("Enter a number (for example 300.5).")).toBeInTheDocument();
    expect(screen.getByText("Must be between 0 and 150 Nm.")).toBeInTheDocument();
    expect(calls).toBe(0);
  });

  it("sends a real prediction request and shows the score, threshold and warnings", async () => {
    let body: unknown;
    server.use(
      http.post(api("/predict"), async ({ request }) => {
        body = await request.json();
        const { predictionResultFixture } = await import("@/test/fixtures");
        return HttpResponse.json(predictionResultFixture);
      }),
    );
    renderRoute("/predict");
    await screen.findByRole("form", { name: "Prediction input" });
    await userEvent.click(screen.getByRole("button", { name: "Use reference values" }));
    await fill({ Torque: "90" });
    expect(
      screen.getByText("Outside the training range: the prediction will be an extrapolation."),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Predict" }));

    expect(await screen.findByText("Stored as #7")).toBeInTheDocument();
    expect(body).toEqual({
      product_type: "L",
      air_temperature: 300,
      process_temperature: 310,
      rotational_speed: 1500,
      torque: 90,
      tool_wear: 108,
    });
    const result = screen.getByRole("region", { name: "Result" });
    expect(within(result).getByText("Failure risk")).toBeInTheDocument();
    expect(within(result).getByText("0.910")).toBeInTheDocument();
    expect(
      within(result).getByRole("img", {
        name: "Risk score 0.910, at or above the decision threshold 0.5",
      }),
    ).toBeInTheDocument();
    expect(within(result).getByText("Not a probability.")).toBeInTheDocument();
    expect(
      within(result).getByText(/of 150 validation machines .* 44 failed \(29.3%\)/),
    ).toBeInTheDocument();
    expect(within(result).getByText(/Torque: 90 \(seen in training: 9–77\)/)).toBeInTheDocument();
    expect(
      within(result).getByRole("link", { name: "View in the prediction history" }),
    ).toHaveAttribute("href", "/history");
  });

  it("maps API validation errors back onto the fields", async () => {
    server.use(
      http.post(api("/predict"), () =>
        HttpResponse.json(
          {
            error: "validation_error",
            message: "Invalid input.",
            details: [{ field: "tool_wear", issue: "Input should be less than or equal to 400" }],
            request_id: "r1",
          },
          { status: 422 },
        ),
      ),
    );
    renderRoute("/predict");
    await screen.findByRole("form", { name: "Prediction input" });
    await userEvent.click(screen.getByRole("button", { name: "Use reference values" }));
    await userEvent.click(screen.getByRole("button", { name: "Predict" }));
    expect(
      await screen.findByText("Input should be less than or equal to 400"),
    ).toBeInTheDocument();
    expect(screen.getByText("Input rejected by the API")).toBeInTheDocument();
    expect(screen.getByLabelText("Tool wear")).toHaveFocus();
  });

  it("reports a model that is not ready, and an unsaved prediction", async () => {
    let call = 0;
    server.use(
      http.post(api("/predict"), async () => {
        call += 1;
        if (call === 1) return errorEnvelope(503, "model_not_ready", "The model is not loaded.");
        const { predictionResultFixture } = await import("@/test/fixtures");
        return HttpResponse.json({
          ...predictionResultFixture,
          id: null,
          stored: false,
          label: "normal",
          prediction: 0,
          risk_score: 0.1,
          out_of_range: [],
          score_band: null,
        });
      }),
    );
    renderRoute("/predict");
    await screen.findByRole("form", { name: "Prediction input" });
    await userEvent.click(screen.getByRole("button", { name: "Use reference values" }));
    await userEvent.click(screen.getByRole("button", { name: "Predict" }));
    expect(await screen.findByText("Model not ready")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Not stored")).toBeInTheDocument();
    expect(
      screen.getByText("The prediction is valid but could not be saved in the history database."),
    ).toBeInTheDocument();
    expect(screen.getByText(/below the decision threshold/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "View in the prediction history" })).toBeNull();
  });

  it("clears the form and the result", async () => {
    renderRoute("/predict");
    await screen.findByRole("form", { name: "Prediction input" });
    await userEvent.click(screen.getByRole("button", { name: "Use reference values" }));
    expect(screen.getByLabelText("Torque")).toHaveValue("40");
    await userEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(screen.getByLabelText("Torque")).toHaveValue("");
    expect(screen.getByText("No prediction yet")).toBeInTheDocument();
  });

  it("shows an error when the input schema cannot be loaded", async () => {
    server.use(http.get(api("/model/input-schema"), () => HttpResponse.error()));
    renderRoute("/predict");
    expect(await screen.findByText("API unreachable", { selector: "p" })).toBeInTheDocument();
  });
});

describe("Prediction history page", () => {
  it("lists stored predictions and builds the export link", async () => {
    renderRoute("/history");
    const table = await screen.findByRole("table", { name: "Stored predictions 1 to 2 of 2" });
    expect(within(table).getAllByRole("row")).toHaveLength(3);
    expect(within(table).getByText("0.810")).toBeInTheDocument();
    expect(screen.getByText("1–2 of 2")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Export CSV" })).toHaveAttribute(
      "href",
      "/api/predictions/export",
    );
  });

  it("applies filters through the URL and the API query", async () => {
    const seen: URLSearchParams[] = [];
    server.use(
      http.get(api("/predictions"), ({ request }) => {
        seen.push(new URL(request.url).searchParams);
        return HttpResponse.json(recentFixture);
      }),
    );
    const { router } = renderRoute("/history");
    await screen.findByRole("table");
    await userEvent.selectOptions(screen.getByLabelText("Predicted class"), "failure_risk");
    await userEvent.selectOptions(screen.getByLabelText("Product variant"), "L");
    await userEvent.type(screen.getByLabelText("Min risk score"), "0.5");
    await userEvent.type(screen.getByLabelText("From (UTC day)"), "2026-12-01");
    await userEvent.type(screen.getByLabelText("To (UTC day, inclusive)"), "2026-12-17");
    await userEvent.click(screen.getByRole("button", { name: "Apply filters" }));

    await waitFor(() => expect(router.state.location.search).toContain("label=failure_risk"));
    const search = new URLSearchParams(router.state.location.search);
    expect(Object.fromEntries(search)).toEqual({
      label: "failure_risk",
      product_type: "L",
      min_score: "0.5",
      date_from: "2026-12-01",
      date_to: "2026-12-17",
    });
    await waitFor(() => expect(seen.at(-1)?.get("label")).toBe("failure_risk"));
    const last = seen.at(-1)!;
    expect(last.get("date_from")).toBe("2026-12-01T00:00:00Z");
    expect(last.get("date_to")).toBe("2026-12-17T23:59:59.999999Z");
    expect(last.get("offset")).toBe("0");
    expect(screen.getByText("5 active filters")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Export CSV" }).getAttribute("href")).toContain(
      "label=failure_risk",
    );
    await userEvent.click(screen.getByRole("button", { name: "Reset" }));
    await waitFor(() => expect(router.state.location.search).toBe(""));
  });

  it("rejects inconsistent filters without calling the API", async () => {
    renderRoute("/history");
    await screen.findByRole("table");
    await userEvent.type(screen.getByLabelText("Min risk score"), "0.8");
    await userEvent.type(screen.getByLabelText("Max risk score"), "0.2");
    await userEvent.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(
      screen.getByText("The minimum score must be less than or equal to the maximum score."),
    ).toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Max risk score"));
    await userEvent.type(screen.getByLabelText("Max risk score"), "7");
    await userEvent.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(screen.getByText("Risk scores must be numbers between 0 and 1.")).toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Max risk score"));
    await userEvent.type(screen.getByLabelText("From (UTC day)"), "2026-12-17");
    await userEvent.type(screen.getByLabelText("To (UTC day, inclusive)"), "2026-12-01");
    await userEvent.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(
      screen.getByText("The start date must be on or before the end date."),
    ).toBeInTheDocument();
  });

  it("paginates with the requested page size", async () => {
    const offsets: string[] = [];
    server.use(
      http.get(api("/predictions"), ({ request }) => {
        const params = new URL(request.url).searchParams;
        offsets.push(`${params.get("limit")}/${params.get("offset")}`);
        return HttpResponse.json({
          ...recentFixture,
          total: 45,
          limit: 20,
          offset: Number(params.get("offset")),
        });
      }),
    );
    renderRoute("/history?page=2");
    expect(await screen.findByText("Page 2 of 3")).toBeInTheDocument();
    expect(offsets).toContain("20/20");
    await userEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(await screen.findByText("Page 3 of 3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next page" })).toBeDisabled();
    await userEvent.selectOptions(screen.getByLabelText("Rows"), "50");
    expect(await screen.findByText("Page 1 of 1")).toBeInTheDocument();
    expect(offsets).toContain("50/0");
  });

  it("distinguishes an empty history from an empty filter result", async () => {
    server.use(
      http.get(api("/predictions"), () =>
        HttpResponse.json({ items: [], total: 0, limit: 20, offset: 0 }),
      ),
    );
    const view = renderRoute("/history");
    expect(await screen.findByText("No prediction stored yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Make a prediction" })).toHaveAttribute(
      "href",
      "/predict",
    );
    view.unmount();

    renderRoute("/history?label=normal");
    expect(await screen.findByText("No prediction matches these filters")).toBeInTheDocument();
  });

  it("offers the last page when the requested page is past the end", async () => {
    server.use(
      http.get(api("/predictions"), () =>
        HttpResponse.json({ items: [], total: 3, limit: 20, offset: 100 }),
      ),
    );
    renderRoute("/history?page=6");
    expect(await screen.findByText("This page is empty")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Go to the last page" })).toBeInTheDocument();
  });

  it("shows API errors with their request id", async () => {
    server.use(
      http.get(api("/predictions"), () => errorEnvelope(500, "internal_error", "Database down")),
    );
    renderRoute("/history");
    expect(await screen.findByText("Request failed (500)")).toBeInTheDocument();
    expect(screen.getByText("request_id: req-test-1")).toBeInTheDocument();
  });
});
