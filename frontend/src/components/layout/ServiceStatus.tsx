/** Compact, always-visible service status derived from /health and /ready. */

import { Link } from "react-router";

import { useHealth, useReady } from "@/api/queries";

import { serviceStatus } from "@/lib/status";

import { StatusBadge } from "../ui/StatusBadge";

export function ServiceStatus() {
  const { status, label } = serviceStatus(useHealth(), useReady());
  return (
    <Link
      to="/system"
      className="rounded-full focus-visible:outline-2 focus-visible:outline-primary"
    >
      <span className="sr-only">Service status: </span>
      <StatusBadge status={status} label={label} />
    </Link>
  );
}
