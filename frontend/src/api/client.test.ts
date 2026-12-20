import { http, HttpResponse } from "msw";

import { api, errorEnvelope, server } from "@/test/server";

import { ApiError, apiRequest, buildUrl } from "./client";

describe("buildUrl", () => {
  it("uses the relative base path and drops empty query values", () => {
    expect(
      buildUrl("/predictions", { limit: 5, label: undefined, product_type: "", x: null }),
    ).toBe("/api/predictions?limit=5");
    expect(buildUrl("health")).toBe("/api/health");
  });
});

describe("apiRequest", () => {
  it("returns parsed JSON on success, on the page's own origin", async () => {
    let seenUrl = "";
    server.use(
      http.get(api("/health"), ({ request }) => {
        seenUrl = request.url;
        return HttpResponse.json({ status: "ok" });
      }),
    );
    await expect(apiRequest("/health")).resolves.toEqual({ status: "ok" });
    expect(seenUrl).toBe(`${window.location.origin}/api/health`);
  });

  it("sends JSON bodies", async () => {
    server.use(
      http.post(api("/echo"), async ({ request }) => HttpResponse.json(await request.json())),
    );
    await expect(apiRequest("/echo", { method: "POST", body: { a: 1 } })).resolves.toEqual({
      a: 1,
    });
  });

  it("turns the error envelope into an ApiError", async () => {
    server.use(
      http.get(api("/model-card"), () => errorEnvelope(503, "model_not_ready", "Not loaded")),
    );
    const error = await apiRequest("/model-card").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      kind: "http",
      status: 503,
      code: "model_not_ready",
      message: "Not loaded",
      requestId: "req-test-1",
      retryable: true,
    });
  });

  it("marks client errors as not retryable", async () => {
    server.use(http.get(api("/predictions"), () => errorEnvelope(422, "validation_error", "Bad")));
    const error = (await apiRequest("/predictions").catch((e: unknown) => e)) as ApiError;
    expect(error.retryable).toBe(false);
  });

  it("handles a non-JSON error body", async () => {
    server.use(http.get(api("/health"), () => new HttpResponse("oops", { status: 500 })));
    const error = (await apiRequest("/health").catch((e: unknown) => e)) as ApiError;
    expect(error.code).toBe("http_500");
    expect(error.message).toContain("500");
  });

  it("treats a gateway error without envelope as an unreachable API", async () => {
    server.use(http.get(api("/health"), () => new HttpResponse("Bad Gateway", { status: 502 })));
    const error = (await apiRequest("/health").catch((e: unknown) => e)) as ApiError;
    expect(error).toMatchObject({ kind: "network", status: 502, retryable: true });
    expect(error.message).toContain("proxy answered HTTP 502");
  });

  it("rejects an invalid JSON success body", async () => {
    server.use(http.get(api("/health"), () => new HttpResponse("{bad", { status: 200 })));
    const error = (await apiRequest("/health").catch((e: unknown) => e)) as ApiError;
    expect(error.kind).toBe("invalid_response");
  });

  it("accepts an empty success body", async () => {
    server.use(http.get(api("/health"), () => new HttpResponse(null, { status: 200 })));
    await expect(apiRequest("/health")).resolves.toBeNull();
  });

  it("reports an unreachable API as a network error", async () => {
    server.use(http.get(api("/health"), () => HttpResponse.error()));
    const error = (await apiRequest("/health").catch((e: unknown) => e)) as ApiError;
    expect(error.kind).toBe("network");
    expect(error.retryable).toBe(true);
  });

  it("returns accepted non-2xx statuses as data", async () => {
    server.use(
      http.get(api("/ready"), () =>
        HttpResponse.json({ status: "not_ready", reason: "missing" }, { status: 503 }),
      ),
    );
    await expect(apiRequest("/ready", { acceptStatuses: [503] })).resolves.toEqual({
      status: "not_ready",
      reason: "missing",
    });
  });

  it("propagates a caller abort", async () => {
    const controller = new AbortController();
    controller.abort();
    await expect(apiRequest("/health", { signal: controller.signal })).rejects.not.toBeInstanceOf(
      ApiError,
    );
  });
});
