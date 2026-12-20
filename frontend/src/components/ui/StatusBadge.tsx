/** Status indicator: colour is always paired with an icon and a text label. */

import { CircleAlert, CircleCheck, CircleHelp, CircleX } from "lucide-react";

import { cx } from "@/lib/cx";

export type Status = "good" | "warning" | "critical" | "unknown";

const STYLES: Record<Status, { className: string; Icon: typeof CircleCheck }> = {
  good: { className: "bg-good-soft text-good-text", Icon: CircleCheck },
  warning: { className: "bg-warning-soft text-warning-text", Icon: CircleAlert },
  critical: { className: "bg-critical-soft text-critical-text", Icon: CircleX },
  unknown: { className: "bg-surface-2 text-muted", Icon: CircleHelp },
};

export function StatusBadge({ status, label }: { status: Status; label: string }) {
  const { className, Icon } = STYLES[status];
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium",
        className,
      )}
    >
      <Icon size={14} aria-hidden="true" />
      {label}
    </span>
  );
}
