/** Runtime configuration compiled from VITE_* variables (never secrets). */

function normalizeBasePath(value: string | undefined): string {
  const raw = (value ?? "").trim() || "/api";
  const withSlash = raw.startsWith("/") ? raw : `/${raw}`;
  return withSlash.replace(/\/+$/, "");
}

export const config = {
  /** Relative API prefix: the browser never knows the API host (same-origin proxy). */
  apiBasePath: normalizeBasePath(import.meta.env.VITE_API_BASE_PATH),
  requestTimeoutMs: 10_000,
  healthRefreshMs: 15_000,
} as const;

export { normalizeBasePath };
