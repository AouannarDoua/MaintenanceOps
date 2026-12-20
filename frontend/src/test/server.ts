/** MSW server for unit tests: default handlers answer like a healthy API. */

import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

import {
  inputSchemaFixture,
  modelCardFixture,
  performanceFixture,
  predictionResultFixture,
  recentFixture,
  statsFixture,
  systemInfoFixture,
} from "./fixtures";

export const api = (path: string) => `*/api${path}`;

export const handlers = [
  http.get(api("/health"), () => HttpResponse.json({ status: "ok" })),
  http.get(api("/ready"), () => HttpResponse.json({ status: "ready", model_version: "C1-test" })),
  http.get(api("/system/info"), () => HttpResponse.json(systemInfoFixture)),
  http.get(api("/model-card"), () => HttpResponse.json(modelCardFixture)),
  http.get(api("/predictions/stats"), () => HttpResponse.json(statsFixture)),
  http.get(api("/predictions"), () => HttpResponse.json(recentFixture)),
  http.get(api("/model/input-schema"), () => HttpResponse.json(inputSchemaFixture)),
  http.post(api("/predict"), () => HttpResponse.json(predictionResultFixture)),
  http.get(api("/model/performance"), () => HttpResponse.json(performanceFixture)),
];

export const server = setupServer(...handlers);

export function errorEnvelope(status: number, error: string, message: string) {
  return HttpResponse.json(
    { error, message, details: null, request_id: "req-test-1" },
    { status, headers: { "X-Request-ID": "req-test-1" } },
  );
}
