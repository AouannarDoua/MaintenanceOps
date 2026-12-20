import type { Status } from "@/components/ui/StatusBadge";

/** Overall service status shown in the header, from /health and /ready. */
export function serviceStatus(
  health: { isPending: boolean; isError: boolean },
  ready: { isPending: boolean; data?: { status: string } },
): { status: Status; label: string } {
  if (health.isPending || ready.isPending) return { status: "unknown", label: "Checking…" };
  if (health.isError) return { status: "critical", label: "API unreachable" };
  if (ready.data?.status === "ready") return { status: "good", label: "Operational" };
  if (ready.data?.status === "not_ready") return { status: "warning", label: "Model not ready" };
  return { status: "warning", label: "Readiness unknown" };
}
