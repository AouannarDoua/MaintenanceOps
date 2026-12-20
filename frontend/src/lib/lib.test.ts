import { ApiError } from "@/api/client";
import { normalizeBasePath } from "@/config";

import { cx } from "./cx";
import { describeError } from "./errors";
import {
  formatDateTime,
  formatDecimal,
  formatDuration,
  formatInteger,
  formatMs,
  formatPercent,
  formatRelative,
  formatShortDate,
  MISSING,
  shortHash,
} from "./format";
import { serviceStatus } from "./status";

describe("format", () => {
  it("never invents a value for missing data", () => {
    for (const fn of [formatInteger, formatDecimal, formatPercent, formatMs, formatDuration]) {
      expect(fn(null)).toBe(MISSING);
      expect(fn(undefined)).toBe(MISSING);
    }
    expect(formatDecimal(Number.NaN)).toBe(MISSING);
    expect(formatPercent(Number.NaN)).toBe(MISSING);
    expect(formatDateTime(null)).toBe(MISSING);
    expect(formatDateTime("not a date")).toBe(MISSING);
    expect(formatRelative(null)).toBe(MISSING);
    expect(formatRelative("nope")).toBe(MISSING);
    expect(shortHash(null)).toBe(MISSING);
  });

  it("formats numbers", () => {
    expect(formatInteger(1500)).toBe("1,500");
    expect(formatDecimal(0.770479)).toBe("0.770");
    expect(formatDecimal(0.5, 2)).toBe("0.50");
    expect(formatPercent(0.25)).toBe("25.0%");
    expect(formatMs(6.54)).toBe("6.5 ms");
    expect(formatMs(23.4)).toBe("23 ms");
  });

  it("formats durations", () => {
    expect(formatDuration(0.238)).toBe("238 ms");
    expect(formatDuration(56.7)).toBe("56.7 s");
    expect(formatDuration(125)).toBe("2 min 5 s");
    expect(formatDuration(3900)).toBe("1 h 5 min");
    expect(formatDuration(90_000)).toBe("1 d 1 h");
  });

  it("formats dates in English without shifting UTC days", () => {
    expect(formatShortDate("2026-12-17")).toBe("17 Dec");
    expect(formatShortDate("garbage")).toBe("garbage");
    expect(formatDateTime("2026-12-17T10:00:00Z")).toContain("2026");
  });

  it("formats relative times", () => {
    const now = new Date("2026-12-17T12:00:00Z");
    expect(formatRelative("2026-12-17T11:59:58Z", now)).toBe("just now");
    expect(formatRelative("2026-12-17T11:59:30Z", now)).toBe("30 s ago");
    expect(formatRelative("2026-12-17T11:50:00Z", now)).toBe("10 min ago");
    expect(formatRelative("2026-12-17T09:00:00Z", now)).toBe("3 h ago");
    expect(formatRelative("2026-12-15T12:00:00Z", now)).toBe("2 d ago");
  });

  it("shortens hashes", () => {
    expect(shortHash("abcdef0123456789", 6)).toBe("abcdef");
  });
});

describe("config", () => {
  it("normalizes the API base path to a relative prefix", () => {
    expect(normalizeBasePath(undefined)).toBe("/api");
    expect(normalizeBasePath("")).toBe("/api");
    expect(normalizeBasePath("api/")).toBe("/api");
    expect(normalizeBasePath("/backend//")).toBe("/backend");
  });
});

describe("cx", () => {
  it("joins truthy classes", () => {
    expect(cx("a", false, null, undefined, "b")).toBe("a b");
  });
});

describe("serviceStatus", () => {
  const ok = { isPending: false, isError: false };
  it("derives the header status from the probes", () => {
    expect(serviceStatus({ isPending: true, isError: false }, { isPending: false })).toEqual({
      status: "unknown",
      label: "Checking…",
    });
    expect(serviceStatus({ isPending: false, isError: true }, { isPending: false }).label).toBe(
      "API unreachable",
    );
    expect(serviceStatus(ok, { isPending: false, data: { status: "ready" } }).status).toBe("good");
    expect(serviceStatus(ok, { isPending: false, data: { status: "not_ready" } }).label).toBe(
      "Model not ready",
    );
    expect(serviceStatus(ok, { isPending: false }).label).toBe("Readiness unknown");
  });
});

describe("describeError", () => {
  it("maps API errors to readable titles", () => {
    expect(describeError(new ApiError({ kind: "network", message: "m" })).title).toBe(
      "API unreachable",
    );
    expect(describeError(new ApiError({ kind: "timeout", message: "m" })).title).toBe(
      "Request timed out",
    );
    expect(
      describeError(
        new ApiError({ kind: "http", status: 503, code: "model_not_ready", message: "m" }),
      ).title,
    ).toBe("Model not ready");
    expect(
      describeError(
        new ApiError({ kind: "http", status: 500, code: "internal_error", message: "m" }),
      ).title,
    ).toBe("Request failed (500)");
    expect(describeError(new Error("x")).title).toBe("Unexpected error");
  });
});

describe("query client", () => {
  it("retries once for network / server errors but never for client errors", async () => {
    const { createQueryClient } = await import("@/api/queries");
    const retry = createQueryClient().getDefaultOptions().queries?.retry as (
      n: number,
      e: unknown,
    ) => boolean;
    expect(retry(0, new ApiError({ kind: "network", message: "m" }))).toBe(true);
    expect(retry(1, new ApiError({ kind: "network", message: "m" }))).toBe(false);
    expect(retry(0, new ApiError({ kind: "http", status: 422, message: "m" }))).toBe(false);
    expect(retry(0, new ApiError({ kind: "http", status: 500, message: "m" }))).toBe(true);
    expect(retry(0, new Error("x"))).toBe(true);
  });
});

describe("prediction form", async () => {
  const { inputSchemaFixture: schema } = await import("@/test/fixtures");
  const pf = await import("./predictionForm");
  it("parses numbers strictly", () => {
    expect(pf.parseNumber("300,5")).toBe(300.5);
    expect(pf.parseNumber(" 12 ")).toBe(12);
    for (const bad of ["", "1e3", "12abc", "Infinity", "NaN", "--1"]) {
      expect(pf.parseNumber(bad)).toBeNull();
    }
  });
  it("converts valid values and flags extrapolation", () => {
    const values = pf.toFormValues(schema.reference_input);
    expect(pf.validateForm(values, schema)).toEqual({ errors: {}, input: schema.reference_input });
    expect(pf.outsideTrainingRange({ ...values, torque: "90" }, schema)).toEqual({
      torque: { min: 9, max: 77 },
    });
    expect(pf.outsideTrainingRange({ ...values, torque: "x" }, schema)).toEqual({});
  });
  it("maps server details to fields and ignores unknown ones", () => {
    const error = new ApiError({
      kind: "http",
      status: 422,
      message: "m",
      details: [
        { field: "body.torque", issue: "too big" },
        { field: "unknown", issue: "?" },
      ],
    });
    expect(pf.serverFieldErrors(error)).toEqual({ torque: "too big" });
  });
});

describe("history filters", async () => {
  const hf = await import("./historyFilters");
  it("reads only valid values from the URL", () => {
    const view = hf.readHistoryView(
      new URLSearchParams(
        "label=bogus&product_type=H&min_score=2&max_score=0.4&date_from=17/12/2026&date_to=2026-12-17&model_version=%20C1%20&page=-3&size=33",
      ),
    );
    expect(view).toEqual({
      filters: { product_type: "H", max_score: 0.4, date_to: "2026-12-17", model_version: "C1" },
      page: 1,
      pageSize: 20,
    });
  });
  it("round-trips a view through the URL", () => {
    const view = {
      filters: { label: "normal" as const, min_score: 0 },
      page: 3,
      pageSize: 50,
    };
    expect(hf.readHistoryView(hf.writeHistoryView(view))).toEqual(view);
    expect(hf.writeHistoryView({ filters: {}, page: 1, pageSize: 20 }).toString()).toBe("");
  });
  it("converts UTC days into an inclusive API range", () => {
    expect(hf.toApiQuery({ date_from: "2026-12-01", date_to: "2026-12-02" })).toEqual({
      date_from: "2026-12-01T00:00:00Z",
      date_to: "2026-12-02T23:59:59.999999Z",
    });
    expect(hf.activeFilterCount({ label: "normal", model_version: "" })).toBe(1);
  });
});
