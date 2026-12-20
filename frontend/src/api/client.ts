/**
 * Minimal typed HTTP client for the MaintenanceOps API.
 *
 * Every failure becomes an ApiError with a user-presentable message:
 *  - the API answered with an error envelope -> its code, message, details and request_id;
 *  - the API could not be reached or timed out -> kind "network" / "timeout".
 */

import { config } from "@/config";

import type { ErrorDetail, ErrorEnvelope } from "./types";

export type ApiErrorKind = "http" | "network" | "timeout" | "invalid_response";

export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly status: number | null;
  readonly code: string;
  readonly details: ErrorDetail[];
  readonly requestId: string | null;

  constructor(init: {
    kind: ApiErrorKind;
    message: string;
    status?: number | null;
    code?: string;
    details?: ErrorDetail[] | null;
    requestId?: string | null;
  }) {
    super(init.message);
    this.name = "ApiError";
    this.kind = init.kind;
    this.status = init.status ?? null;
    this.code = init.code ?? init.kind;
    this.details = init.details ?? [];
    this.requestId = init.requestId ?? null;
  }

  /** Client errors (4xx) will not succeed if retried unchanged. */
  get retryable(): boolean {
    return this.kind !== "http" || this.status === null || this.status >= 500;
  }
}

export interface RequestOptions {
  method?: "GET" | "POST";
  body?: unknown;
  query?: Record<string, string | number | boolean | null | undefined>;
  signal?: AbortSignal;
  /** HTTP statuses whose JSON body is a normal result (e.g. 503 on /ready). */
  acceptStatuses?: number[];
}

export function buildUrl(path: string, query?: RequestOptions["query"]): string {
  const url = `${config.apiBasePath}${path.startsWith("/") ? path : `/${path}`}`;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const search = params.toString();
  return search ? `${url}?${search}` : url;
}

function isEnvelope(value: unknown): value is ErrorEnvelope {
  return (
    typeof value === "object" &&
    value !== null &&
    typeof (value as ErrorEnvelope).error === "string" &&
    typeof (value as ErrorEnvelope).message === "string"
  );
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const timeout = AbortSignal.timeout(config.requestTimeoutMs);
  const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout;
  let response: Response;
  try {
    // Same-origin absolute URL (the page's own origin): no API host is ever configured.
    response = await fetch(new URL(buildUrl(path, options.query), window.location.origin), {
      method: options.method ?? "GET",
      headers: {
        Accept: "application/json",
        ...(options.body !== undefined ? { "Content-Type": "application/json" } : {}),
      },
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal,
    });
  } catch (error) {
    if (timeout.aborted) {
      throw new ApiError({ kind: "timeout", message: "The API did not answer in time." });
    }
    if (options.signal?.aborted) throw error;
    throw new ApiError({
      kind: "network",
      message: "Cannot reach the API. Check that the backend is running.",
    });
  }

  const payload = await readJson(response);
  const requestId = response.headers.get("X-Request-ID");
  if (response.ok || options.acceptStatuses?.includes(response.status)) {
    if (payload === undefined) {
      throw new ApiError({
        kind: "invalid_response",
        status: response.status,
        message: "The API returned a response that is not valid JSON.",
        requestId,
      });
    }
    return payload as T;
  }
  if (isEnvelope(payload)) {
    throw new ApiError({
      kind: "http",
      status: response.status,
      code: payload.error,
      message: payload.message,
      details: payload.details,
      requestId: payload.request_id ?? requestId,
    });
  }
  // A gateway error without the API's error envelope comes from the reverse proxy
  // (Vite in development, nginx / ingress in the cloud): the API itself is not reachable.
  if ([502, 503, 504].includes(response.status)) {
    throw new ApiError({
      kind: "network",
      status: response.status,
      message: `Cannot reach the API (the proxy answered HTTP ${response.status}). Check that the backend is running.`,
      requestId,
    });
  }
  throw new ApiError({
    kind: "http",
    status: response.status,
    code: `http_${response.status}`,
    message: `The API answered with HTTP ${response.status}.`,
    requestId,
  });
}
