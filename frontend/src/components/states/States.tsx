/** Loading, error and empty states shared by every data-driven block. */

import { AlertTriangle, Inbox, RefreshCw, WifiOff } from "lucide-react";
import type { ReactNode } from "react";

import { ApiError } from "@/api/client";
import { describeError } from "@/lib/errors";

import { Button, Skeleton } from "../ui/primitives";

export function LoadingState({ label = "Loading", lines = 3 }: { label?: string; lines?: number }) {
  return (
    <div role="status" aria-live="polite" className="space-y-3">
      <span className="sr-only">{label}…</span>
      {Array.from({ length: lines }, (_, i) => (
        <Skeleton key={i} className={i === 0 ? "h-5 w-1/3" : "h-4 w-full"} />
      ))}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { title, message } = describeError(error);
  const requestId = error instanceof ApiError ? error.requestId : null;
  const Icon = error instanceof ApiError && error.kind === "network" ? WifiOff : AlertTriangle;
  return (
    <div
      role="alert"
      className="flex flex-col items-start gap-3 rounded-lg border border-line bg-critical-soft/60 p-4 text-sm"
    >
      <div className="flex items-start gap-2">
        <Icon size={18} className="mt-0.5 shrink-0 text-critical-text" aria-hidden="true" />
        <div>
          <p className="font-medium text-ink">{title}</p>
          <p className="text-muted">{message}</p>
          {requestId && (
            <p className="mt-1 font-mono text-xs text-muted">request_id: {requestId}</p>
          )}
        </div>
      </div>
      {onRetry && (
        <Button onClick={onRetry}>
          <RefreshCw size={14} aria-hidden="true" />
          Retry
        </Button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  message,
  action,
  icon,
}: {
  title: string;
  message: ReactNode;
  action?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-line px-6 py-10 text-center">
      <span className="text-muted" aria-hidden="true">
        {icon ?? <Inbox size={28} />}
      </span>
      <p className="font-medium text-ink">{title}</p>
      <p className="max-w-md text-sm text-muted">{message}</p>
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

/** Renders loading / error states of a query, or its content once data is available. */
export function QueryView<T>({
  query,
  loading,
  children,
}: {
  query: { data: T | undefined; error: unknown; isPending: boolean; refetch: () => unknown };
  loading?: ReactNode;
  children: (data: T) => ReactNode;
}) {
  if (query.isPending) return <>{loading ?? <LoadingState />}</>;
  if (query.data === undefined) {
    return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  }
  return <>{children(query.data)}</>;
}
