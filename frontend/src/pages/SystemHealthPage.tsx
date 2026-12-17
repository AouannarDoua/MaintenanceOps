/** System Health: probes, model loading, database and runtime, refreshed automatically. */

import { useQueryClient } from "@tanstack/react-query";
import { Activity, Database, HeartPulse, Package, RefreshCw } from "lucide-react";
import type { ReactNode } from "react";

import { useHealth, useReady, useSystemInfo } from "@/api/queries";
import type { ReadyResponse } from "@/api/types";
import { PageHeader } from "@/components/layout/PageHeader";
import { LoadingState, QueryView } from "@/components/states/States";
import { Button, Card, KeyValueList, Skeleton } from "@/components/ui/primitives";
import { type Status, StatusBadge } from "@/components/ui/StatusBadge";
import { config } from "@/config";
import {
  formatDateTime,
  formatDecimal,
  formatDuration,
  formatInteger,
  formatRelative,
  MISSING,
  shortHash,
} from "@/lib/format";

function ProbeCard({
  icon,
  title,
  status,
  label,
  detail,
}: {
  icon: ReactNode;
  title: string;
  status: Status;
  label: string;
  detail: ReactNode;
}) {
  return (
    <div className="rounded-xl border border-line bg-surface p-4 shadow-sm">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-2 text-sm font-medium text-ink">
          <span className="text-muted" aria-hidden="true">
            {icon}
          </span>
          {title}
        </span>
        <StatusBadge status={status} label={label} />
      </div>
      <p className="mt-3 min-h-10 break-words text-xs text-muted">{detail}</p>
    </div>
  );
}

function readinessProbe(ready: ReadyResponse | undefined, failed: boolean) {
  if (failed || !ready)
    return { status: "critical" as Status, label: "No answer", detail: "GET /ready failed." };
  if (ready.status === "ready") {
    return { status: "good" as Status, label: "Ready", detail: `Serving ${ready.model_version}` };
  }
  return {
    status: "warning" as Status,
    label: "Not ready",
    detail: ready.reason ?? "No reason given.",
  };
}

export function SystemHealthPage() {
  const queryClient = useQueryClient();
  const health = useHealth();
  const ready = useReady();
  const info = useSystemInfo();
  const refreshing = health.isFetching || ready.isFetching || info.isFetching;

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["health"] });
    void queryClient.invalidateQueries({ queryKey: ["ready"] });
    void queryClient.invalidateQueries({ queryKey: ["system-info"] });
  };

  const apiDown = health.isError;
  const readiness = readinessProbe(ready.data, ready.isError);

  return (
    <>
      <PageHeader
        title="System Health"
        description={`State of the API, the served model and the history database. Refreshed every ${config.healthRefreshMs / 1000} s.`}
        actions={
          <Button onClick={refresh} disabled={refreshing}>
            <RefreshCw
              size={14}
              className={refreshing ? "animate-spin" : undefined}
              aria-hidden="true"
            />
            Refresh
          </Button>
        }
      />

      {health.isPending || ready.isPending ? (
        <div
          className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"
          role="status"
          aria-label="Loading probes"
        >
          {Array.from({ length: 4 }, (_, i) => (
            <Skeleton key={i} className="h-[104px] rounded-xl" />
          ))}
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <ProbeCard
            icon={<HeartPulse size={16} />}
            title="Liveness"
            status={apiDown ? "critical" : "good"}
            label={apiDown ? "Down" : "Alive"}
            detail={apiDown ? "GET /health does not answer." : "GET /health answers 200."}
          />
          <ProbeCard icon={<Activity size={16} />} title="Readiness" {...readiness} />
          <ProbeCard
            icon={<Package size={16} />}
            title="Model"
            status={info.data ? (info.data.model.ready ? "good" : "critical") : "unknown"}
            label={info.data ? (info.data.model.ready ? "Loaded" : "Not loaded") : "Unknown"}
            detail={
              info.data
                ? info.data.model.ready
                  ? `Verified bundle loaded in ${formatDuration(info.data.model.load_duration_seconds)}.`
                  : (info.data.model.load_error ?? "No bundle loaded.")
                : MISSING
            }
          />
          <ProbeCard
            icon={<Database size={16} />}
            title="History database"
            status={info.data ? (info.data.database.reachable ? "good" : "critical") : "unknown"}
            label={
              info.data ? (info.data.database.reachable ? "Reachable" : "Unreachable") : "Unknown"
            }
            detail={
              info.data
                ? `${info.data.database.backend} · ${formatInteger(info.data.database.predictions_stored)} predictions stored`
                : MISSING
            }
          />
        </div>
      )}

      <div className="mt-6">
        <QueryView
          query={info}
          loading={<LoadingState label="Loading system information" lines={6} />}
        >
          {(data) => (
            <div className="grid gap-6 lg:grid-cols-2">
              <Card
                title="Application"
                description={`Last checked ${formatRelative(data.checked_at)}`}
              >
                <KeyValueList
                  items={[
                    { label: "Service", value: data.app.name },
                    { label: "Version", value: data.app.version },
                    { label: "Environment", value: data.app.environment },
                    {
                      label: "Build commit",
                      value: data.app.git_sha ? shortHash(data.app.git_sha) : "Not set (local run)",
                      mono: Boolean(data.app.git_sha),
                      title: data.app.git_sha ?? undefined,
                    },
                    { label: "Started", value: formatDateTime(data.app.started_at) },
                    { label: "Uptime", value: formatDuration(data.app.uptime_seconds) },
                  ]}
                />
              </Card>
              <Card
                title="Served model"
                description="Read from the verified bundle loaded at startup"
              >
                <KeyValueList
                  items={[
                    { label: "Version", value: data.model.model_version ?? MISSING, mono: true },
                    {
                      label: "Artifact SHA-256",
                      value: shortHash(data.model.artifact_sha256, 16),
                      mono: true,
                      title: data.model.artifact_sha256 ?? undefined,
                    },
                    { label: "Loaded at", value: formatDateTime(data.model.loaded_at) },
                    {
                      label: "Load time",
                      value:
                        data.model.load_duration_seconds === null
                          ? MISSING
                          : `${formatDecimal(data.model.load_duration_seconds, 3)} s`,
                    },
                    { label: "Bundle directory", value: data.model.bundle_dir, mono: true },
                  ]}
                />
                {data.model.load_error && (
                  <p className="mt-3 rounded-lg bg-critical-soft p-3 font-mono text-xs text-critical-text">
                    {data.model.load_error}
                  </p>
                )}
              </Card>
              <Card title="Runtime" description="Process running the API">
                <KeyValueList
                  items={[
                    {
                      label: "Python",
                      value: `${data.runtime.python} (${data.runtime.implementation})`,
                    },
                    { label: "System", value: `${data.runtime.os} · ${data.runtime.machine}` },
                    { label: "Logical CPUs (host)", value: formatInteger(data.runtime.cpu_count) },
                    { label: "Process id", value: String(data.runtime.pid) },
                    {
                      label: "Resident memory",
                      value:
                        data.runtime.process_rss_mb === null
                          ? "Not available on this OS"
                          : `${formatDecimal(data.runtime.process_rss_mb, 1)} MiB`,
                    },
                    ...Object.entries(data.runtime.thread_env).map(([name, value]) => ({
                      label: name,
                      value: value ?? "Not set",
                      mono: true,
                    })),
                  ]}
                />
              </Card>
              <Card title="Libraries" description="Versions installed in the API process">
                <KeyValueList
                  items={Object.entries(data.runtime.libraries).map(([name, version]) => ({
                    label: name,
                    value: version ?? "Not installed",
                    mono: true,
                  }))}
                />
              </Card>
            </div>
          )}
        </QueryView>
      </div>
    </>
  );
}
