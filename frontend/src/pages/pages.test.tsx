import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";

import { emptyStatsFixture, systemInfoFixture } from "@/test/fixtures";
import { renderRoute } from "@/test/render";
import { api, errorEnvelope, server } from "@/test/server";

// Pages are lazy-loaded: transform them once up front so findBy* timeouts measure the UI only.
beforeAll(async () => {
  await Promise.all([import("./DashboardPage"), import("./SystemHealthPage")]);
});

describe("Dashboard", () => {
  it("shows real statistics, the loaded model and the latest predictions", async () => {
    renderRoute("/");
    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();

    expect(await screen.findByText("25.0% of all predictions")).toBeInTheDocument();
    expect(screen.getByText("0.313")).toBeInTheDocument(); // mean risk score
    expect(screen.getByText("12 ms")).toBeInTheDocument(); // p95 latency
    expect(screen.getByText("Model score, not a calibrated probability")).toBeInTheDocument();

    const model = await screen.findByRole("region", { name: "Loaded model" });
    expect(within(model).getByText("C1-test")).toBeInTheDocument();
    expect(within(model).getByText("0.611")).toBeInTheDocument();
    expect(within(model).getByText(/200 machines, 20 failures/)).toBeInTheDocument();

    const latest = await screen.findByRole("region", { name: "Latest predictions" });
    expect(within(latest).getByText("0.810")).toBeInTheDocument();
    expect(within(latest).getByText("Failure risk")).toBeInTheDocument();
    expect(within(latest).getByText("Normal")).toBeInTheDocument();

    const chart = screen.getByRole("table", { name: "Daily predictions (UTC days)" });
    expect(within(chart).getAllByRole("row")).toHaveLength(4);

    const service = screen.getByRole("region", { name: "Service" });
    expect(await within(service).findByText("Reachable · sqlite")).toBeInTheDocument();
    expect(
      screen.getByText(/1 prediction\(s\) had inputs outside the training range/),
    ).toBeInTheDocument();
  });

  it("asks for the selected time range", async () => {
    const seen: string[] = [];
    server.use(
      http.get(api("/predictions/stats"), ({ request }) => {
        seen.push(new URL(request.url).searchParams.get("days") ?? "");
        return HttpResponse.json(emptyStatsFixture);
      }),
    );
    renderRoute("/");
    await screen.findByText("No prediction stored yet");
    await userEvent.click(screen.getByRole("radio", { name: "7 days" }));
    await waitFor(() => expect(seen).toContain("7"));
    expect(seen[0]).toBe("30");
    expect(screen.getByRole("radio", { name: "7 days" })).toHaveAttribute("aria-checked", "true");
  });

  it("shows explicit empty states when nothing has been predicted", async () => {
    server.use(
      http.get(api("/predictions/stats"), () => HttpResponse.json(emptyStatsFixture)),
      http.get(api("/predictions"), () =>
        HttpResponse.json({ items: [], total: 0, limit: 5, offset: 0 }),
      ),
    );
    renderRoute("/");
    expect(await screen.findByText("No predictions in this period")).toBeInTheDocument();
    expect(screen.getByText("Share not available")).toBeInTheDocument();
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(2);
    expect(await screen.findByText("No prediction stored yet.")).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Daily predictions (UTC days)" })).toBeNull();
  });

  it("shows an error with retry when the statistics cannot be loaded", async () => {
    let calls = 0;
    server.use(
      http.get(api("/predictions/stats"), () => {
        calls += 1;
        return calls === 1 ? HttpResponse.error() : HttpResponse.json(emptyStatsFixture);
      }),
    );
    renderRoute("/");
    expect(await screen.findByText("API unreachable", { selector: "p" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("No predictions in this period")).toBeInTheDocument();
  });

  it("explains when the model is not ready", async () => {
    server.use(
      http.get(api("/model-card"), () =>
        errorEnvelope(503, "model_not_ready", "The model is not loaded."),
      ),
    );
    renderRoute("/");
    const model = await screen.findByRole("region", { name: "Loaded model" });
    expect(await within(model).findByText("Model not ready")).toBeInTheDocument();
    expect(within(model).getByText("request_id: req-test-1")).toBeInTheDocument();
  });
});

describe("System Health", () => {
  it("shows probes and runtime information", async () => {
    renderRoute("/system");
    expect(await screen.findByRole("heading", { name: "System Health" })).toBeInTheDocument();
    expect(await screen.findByText("Alive")).toBeInTheDocument();
    expect(await screen.findByText("Serving C1-test")).toBeInTheDocument();
    expect(await screen.findByText("Verified bundle loaded in 250 ms.")).toBeInTheDocument();
    expect(screen.getByText("sqlite · 4 predictions stored")).toBeInTheDocument();
    expect(screen.getByText("1 h 5 min")).toBeInTheDocument();
    expect(screen.getByText("170.5 MiB")).toBeInTheDocument();
    expect(screen.getByText("Not set (local run)")).toBeInTheDocument();
    expect(screen.getByText("1.10.0")).toBeInTheDocument();
  });

  it("reports a model that failed to load", async () => {
    server.use(
      http.get(api("/ready"), () =>
        HttpResponse.json(
          { status: "not_ready", reason: "integrity check failed" },
          { status: 503 },
        ),
      ),
      http.get(api("/system/info"), () =>
        HttpResponse.json({
          ...systemInfoFixture,
          model: {
            ...systemInfoFixture.model,
            ready: false,
            load_error: "BundleError: boom",
            model_version: null,
          },
          database: { ...systemInfoFixture.database, reachable: false, predictions_stored: null },
          runtime: { ...systemInfoFixture.runtime, process_rss_mb: null },
        }),
      ),
    );
    renderRoute("/system");
    expect(await screen.findByText("integrity check failed")).toBeInTheDocument();
    expect(screen.getByText("Not ready")).toBeInTheDocument();
    expect(await screen.findAllByText("BundleError: boom")).toHaveLength(2);
    expect(screen.getByText("Unreachable")).toBeInTheDocument();
    expect(screen.getByText("Not available on this OS")).toBeInTheDocument();
    expect(await screen.findByText("Model not ready")).toBeInTheDocument(); // header status
  });

  it("reports an unreachable API", async () => {
    server.use(
      http.get(api("/health"), () => HttpResponse.error()),
      http.get(api("/ready"), () => HttpResponse.error()),
      http.get(api("/system/info"), () => HttpResponse.error()),
    );
    renderRoute("/system");
    expect(await screen.findByText("Down")).toBeInTheDocument();
    expect(screen.getByText("No answer")).toBeInTheDocument();
    expect(
      await screen.findByText("Cannot reach the API. Check that the backend is running."),
    ).toBeInTheDocument();
    expect(screen.getAllByText("API unreachable").length).toBeGreaterThanOrEqual(1);
  });

  it("refreshes on demand", async () => {
    let calls = 0;
    server.use(
      http.get(api("/system/info"), () => {
        calls += 1;
        return HttpResponse.json(systemInfoFixture);
      }),
    );
    renderRoute("/system");
    await screen.findByText("sqlite · 4 predictions stored");
    await userEvent.click(screen.getByRole("button", { name: "Refresh" }));
    await waitFor(() => expect(calls).toBeGreaterThanOrEqual(2));
  });
});

describe("Layout and navigation", () => {
  it("lists the six pages and marks the ones not built yet", async () => {
    renderRoute("/");
    const nav = screen.getAllByRole("navigation", { name: "Main" })[0]!;
    const links = within(nav).getAllByRole("link");
    expect(links.map((l) => l.textContent?.replace("Soon", ""))).toEqual([
      "Dashboard",
      "Prediction",
      "Prediction History",
      "Model Performance",
      "Model Information",
      "System Health",
    ]);
    expect(within(nav).getAllByText("Soon")).toHaveLength(4);
    expect(await screen.findByText("Operational")).toBeInTheDocument();
  });

  it("shows a placeholder for a planned page, without data", async () => {
    renderRoute("/performance");
    expect(await screen.findByRole("heading", { name: "Model Performance" })).toBeInTheDocument();
    expect(screen.getByText("Delivered in phase 8")).toBeInTheDocument();
  });

  it("shows a not-found page for unknown addresses", async () => {
    renderRoute("/does-not-exist");
    expect(await screen.findByText("Page not found")).toBeInTheDocument();
  });

  it("opens and closes the mobile navigation drawer", async () => {
    renderRoute("/");
    await userEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    expect(screen.getByRole("dialog", { name: "Navigation" })).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    const dialog = screen.getByRole("dialog", { name: "Navigation" });
    await userEvent.click(within(dialog).getByRole("link", { name: /System Health/ }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(await screen.findByRole("heading", { name: "System Health" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Close navigation" })[0]!);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("switches and remembers the theme", async () => {
    renderRoute("/");
    await userEvent.click(screen.getByRole("button", { name: "Dark theme" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(window.localStorage.getItem("maintenanceops.theme")).toBe("dark");
    expect(screen.getByRole("button", { name: "Dark theme" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await userEvent.click(screen.getByRole("button", { name: "System theme" }));
    expect(window.localStorage.getItem("maintenanceops.theme")).toBeNull();
    expect(document.documentElement.dataset.theme).toBe("light");
    await userEvent.click(screen.getByRole("button", { name: "Light theme" }));
    expect(document.documentElement.dataset.theme).toBe("light");
  });
});
