import {
  ChevronLeft,
  ChevronRight,
  Download,
  Filter,
  SearchX,
  TriangleAlert,
  X,
} from "lucide-react";
import { type FormEvent, useId, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { buildUrl } from "@/api/client";
import { usePredictionsPage } from "@/api/queries";
import type { HistoryFilters, Label, PredictionPage, ProductType } from "@/api/types";
import { PageHeader } from "@/components/layout/PageHeader";
import { LabelBadge, RiskScore } from "@/components/RiskScore";
import { EmptyState, ErrorState, LoadingState } from "@/components/states/States";
import { Button, Card } from "@/components/ui/primitives";
import { cx } from "@/lib/cx";
import { formatDateTime, formatInteger } from "@/lib/format";
import {
  activeFilterCount,
  type HistoryView,
  PAGE_SIZES,
  readHistoryView,
  toApiQuery,
  writeHistoryView,
} from "@/lib/historyFilters";

const EXPORT_MAX_ROWS = 10_000;

export function HistoryPage() {
  const [params, setParams] = useSearchParams();
  const view = readHistoryView(params);
  const apiFilters = toApiQuery(view.filters);
  const query = usePredictionsPage(apiFilters, view.pageSize, (view.page - 1) * view.pageSize);
  const setView = (next: HistoryView) => setParams(writeHistoryView(next));
  const exportHref = buildUrl("/predictions/export", { ...apiFilters });

  return (
    <>
      <PageHeader
        title="Prediction History"
        description="Every prediction stored by the API, newest first. Filters are kept in the address bar, so a filtered view survives a reload and can be shared."
        actions={
          <a
            href={exportHref}
            download="predictions.csv"
            className="inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm font-medium text-ink hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-primary"
          >
            <Download size={16} aria-hidden="true" />
            Export CSV
          </a>
        }
      />
      <FiltersCard
        key={params.toString()}
        filters={view.filters}
        onApply={(filters) => setView({ ...view, filters, page: 1 })}
      />
      <Card
        title="Predictions"
        className="mt-6"
        description={
          <>
            Times in your local time zone · date filters use UTC days · CSV export applies the same
            filters (up to {formatInteger(EXPORT_MAX_ROWS)} rows).
          </>
        }
      >
        {query.isPending ? (
          <LoadingState label="Loading predictions" lines={6} />
        ) : query.data === undefined ? (
          <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        ) : (
          <HistoryResults
            page={query.data}
            view={view}
            fetching={query.isFetching}
            onView={setView}
            filtered={activeFilterCount(view.filters) > 0}
          />
        )}
        {query.data !== undefined && query.isError && (
          <div className="mt-4">
            <ErrorState error={query.error} onRetry={() => void query.refetch()} />
          </div>
        )}
      </Card>
    </>
  );
}

function FiltersCard({
  filters,
  onApply,
}: {
  filters: HistoryFilters;
  onApply: (filters: HistoryFilters) => void;
}) {
  const [draft, setDraft] = useState({
    label: filters.label ?? "",
    product_type: filters.product_type ?? "",
    min_score: filters.min_score?.toString() ?? "",
    max_score: filters.max_score?.toString() ?? "",
    date_from: filters.date_from ?? "",
    date_to: filters.date_to ?? "",
    model_version: filters.model_version ?? "",
  });
  const [error, setError] = useState<string | null>(null);
  const ids = {
    label: useId(),
    product: useId(),
    min: useId(),
    max: useId(),
    from: useId(),
    to: useId(),
    model: useId(),
  };
  const set = (key: keyof typeof draft) => (value: string) =>
    setDraft((current) => ({ ...current, [key]: value }));

  function submit(event: FormEvent) {
    event.preventDefault();
    const min = draft.min_score.trim() === "" ? undefined : Number(draft.min_score);
    const max = draft.max_score.trim() === "" ? undefined : Number(draft.max_score);
    for (const v of [min, max]) {
      if (v !== undefined && (!Number.isFinite(v) || v < 0 || v > 1)) {
        setError("Risk scores must be numbers between 0 and 1.");
        return;
      }
    }
    if (min !== undefined && max !== undefined && min > max) {
      setError("The minimum score must be less than or equal to the maximum score.");
      return;
    }
    if (draft.date_from && draft.date_to && draft.date_from > draft.date_to) {
      setError("The start date must be on or before the end date.");
      return;
    }
    setError(null);
    onApply({
      label: (draft.label || undefined) as Label | undefined,
      product_type: (draft.product_type || undefined) as ProductType | undefined,
      min_score: min,
      max_score: max,
      date_from: draft.date_from || undefined,
      date_to: draft.date_to || undefined,
      model_version: draft.model_version.trim() || undefined,
    });
  }

  const active = activeFilterCount(filters);
  const input =
    "mt-1 w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink focus-visible:outline-2 focus-visible:outline-primary";

  return (
    <Card
      title="Filters"
      description={active ? `${active} active filter${active > 1 ? "s" : ""}` : "No filter applied"}
    >
      <form onSubmit={submit} aria-label="History filters" noValidate>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label htmlFor={ids.label} className="text-sm font-medium text-ink">
              Predicted class
            </label>
            <select
              id={ids.label}
              value={draft.label}
              onChange={(e) => set("label")(e.target.value)}
              className={input}
            >
              <option value="">All</option>
              <option value="failure_risk">Failure risk</option>
              <option value="normal">Normal</option>
            </select>
          </div>
          <div>
            <label htmlFor={ids.product} className="text-sm font-medium text-ink">
              Product variant
            </label>
            <select
              id={ids.product}
              value={draft.product_type}
              onChange={(e) => set("product_type")(e.target.value)}
              className={input}
            >
              <option value="">All</option>
              <option value="L">L · Low</option>
              <option value="M">M · Medium</option>
              <option value="H">H · High</option>
            </select>
          </div>
          <div>
            <label htmlFor={ids.min} className="text-sm font-medium text-ink">
              Min risk score
            </label>
            <input
              id={ids.min}
              inputMode="decimal"
              placeholder="0"
              value={draft.min_score}
              onChange={(e) => set("min_score")(e.target.value)}
              className={input}
            />
          </div>
          <div>
            <label htmlFor={ids.max} className="text-sm font-medium text-ink">
              Max risk score
            </label>
            <input
              id={ids.max}
              inputMode="decimal"
              placeholder="1"
              value={draft.max_score}
              onChange={(e) => set("max_score")(e.target.value)}
              className={input}
            />
          </div>
          <div>
            <label htmlFor={ids.from} className="text-sm font-medium text-ink">
              From (UTC day)
            </label>
            <input
              id={ids.from}
              type="date"
              value={draft.date_from}
              onChange={(e) => set("date_from")(e.target.value)}
              className={input}
            />
          </div>
          <div>
            <label htmlFor={ids.to} className="text-sm font-medium text-ink">
              To (UTC day, inclusive)
            </label>
            <input
              id={ids.to}
              type="date"
              value={draft.date_to}
              onChange={(e) => set("date_to")(e.target.value)}
              className={input}
            />
          </div>
          <div className="sm:col-span-2">
            <label htmlFor={ids.model} className="text-sm font-medium text-ink">
              Model version
            </label>
            <input
              id={ids.model}
              maxLength={64}
              placeholder="e.g. C1-b08daf0ec92d"
              value={draft.model_version}
              onChange={(e) => set("model_version")(e.target.value)}
              className={input}
            />
          </div>
        </div>
        {error && (
          <p role="alert" className="mt-3 flex items-center gap-1 text-sm text-critical-text">
            <TriangleAlert size={16} aria-hidden="true" /> {error}
          </p>
        )}
        <div className="mt-4 flex flex-wrap gap-2">
          <Button type="submit" variant="primary">
            <Filter size={16} aria-hidden="true" /> Apply filters
          </Button>
          <Button variant="ghost" onClick={() => onApply({})} disabled={active === 0}>
            <X size={16} aria-hidden="true" /> Reset
          </Button>
        </div>
      </form>
    </Card>
  );
}

function HistoryResults({
  page,
  view,
  fetching,
  filtered,
  onView,
}: {
  page: PredictionPage;
  view: HistoryView;
  fetching: boolean;
  filtered: boolean;
  onView: (view: HistoryView) => void;
}) {
  const totalPages = Math.max(1, Math.ceil(page.total / view.pageSize));
  if (page.total === 0) {
    return filtered ? (
      <EmptyState
        icon={<SearchX size={28} />}
        title="No prediction matches these filters"
        message="Change or reset the filters to see more results."
        action={
          <Button onClick={() => onView({ ...view, filters: {}, page: 1 })}>Reset filters</Button>
        }
      />
    ) : (
      <EmptyState
        title="No prediction stored yet"
        message="Predictions appear here as soon as they are made."
        action={
          <Link to="/predict" className="text-sm font-medium text-primary hover:underline">
            Make a prediction
          </Link>
        }
      />
    );
  }
  if (page.items.length === 0) {
    return (
      <EmptyState
        title="This page is empty"
        message={`There are ${formatInteger(page.total)} matching predictions, on ${totalPages} page(s).`}
        action={
          <Button onClick={() => onView({ ...view, page: totalPages })}>Go to the last page</Button>
        }
      />
    );
  }
  const first = page.offset + 1;
  const last = page.offset + page.items.length;
  return (
    <div aria-busy={fetching}>
      {/* Small screens: one card per prediction (the table is hidden there). */}
      <ul
        className={cx("space-y-3 md:hidden", fetching && "opacity-60")}
        aria-label="Stored predictions"
      >
        {page.items.map((row) => (
          <li key={row.id} className="rounded-lg border border-line p-3 text-sm">
            <div className="flex items-center justify-between gap-2">
              <span className="text-muted">
                #{row.id} · {formatDateTime(row.created_at)}
              </span>
              <LabelBadge label={row.label} />
            </div>
            <div className="mt-2">
              <RiskScore score={row.risk_score} threshold={row.decision_threshold} />
            </div>
            <p className="tabular mt-2 text-xs text-muted">
              {row.product_type} · {row.air_temperature} K · {row.process_temperature} K ·{" "}
              {row.rotational_speed} rpm · {row.torque} Nm · {row.tool_wear} min
            </p>
            {row.out_of_range && (
              <p className="mt-1 inline-flex items-center gap-1 text-xs text-warning-text">
                <TriangleAlert size={12} aria-hidden="true" /> Out of training range
              </p>
            )}
            <p className="mt-1 font-mono text-xs text-muted">{row.model_version}</p>
          </li>
        ))}
      </ul>
      <div className="hidden overflow-x-auto md:block">
        <table className="w-full min-w-[960px] text-sm">
          <caption className="sr-only">
            Stored predictions {first} to {last} of {page.total}
          </caption>
          <thead className="text-left text-xs text-muted">
            <tr className="border-b border-line">
              <th scope="col" className="px-2 pb-2 font-medium">
                #
              </th>
              <th scope="col" className="px-2 pb-2 font-medium">
                Time
              </th>
              <th scope="col" className="px-2 pb-2 font-medium">
                Variant
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                Air K
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                Process K
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                Speed rpm
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                Torque Nm
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                Wear min
              </th>
              <th scope="col" className="px-2 pb-2 font-medium">
                Risk score
              </th>
              <th scope="col" className="px-2 pb-2 font-medium">
                Decision
              </th>
              <th scope="col" className="px-2 pb-2 font-medium">
                Model
              </th>
            </tr>
          </thead>
          <tbody className={fetching ? "opacity-60" : undefined}>
            {page.items.map((row) => (
              <tr key={row.id} className="border-b border-line last:border-0">
                <td className="tabular px-2 py-2 text-muted">{row.id}</td>
                <td className="whitespace-nowrap px-2 py-2 text-ink">
                  {formatDateTime(row.created_at)}
                </td>
                <td className="px-2 py-2 text-ink">{row.product_type}</td>
                <td className="tabular px-2 py-2 text-right">{row.air_temperature}</td>
                <td className="tabular px-2 py-2 text-right">{row.process_temperature}</td>
                <td className="tabular px-2 py-2 text-right">{row.rotational_speed}</td>
                <td className="tabular px-2 py-2 text-right">{row.torque}</td>
                <td className="tabular px-2 py-2 text-right">{row.tool_wear}</td>
                <td className="px-2 py-2">
                  <RiskScore score={row.risk_score} threshold={row.decision_threshold} />
                </td>
                <td className="px-2 py-2">
                  <div className="flex flex-col items-start gap-1">
                    <LabelBadge label={row.label} />
                    {row.out_of_range && (
                      <span className="inline-flex items-center gap-1 text-xs text-warning-text">
                        <TriangleAlert size={12} aria-hidden="true" /> Out of training range
                      </span>
                    )}
                  </div>
                </td>
                <td className="px-2 py-2 font-mono text-xs text-muted">{row.model_version}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pagination
        first={first}
        last={last}
        total={page.total}
        view={view}
        totalPages={totalPages}
        onView={onView}
      />
    </div>
  );
}

function Pagination({
  first,
  last,
  total,
  totalPages,
  view,
  onView,
}: {
  first: number;
  last: number;
  total: number;
  totalPages: number;
  view: HistoryView;
  onView: (view: HistoryView) => void;
}) {
  const sizeId = useId();
  return (
    <nav
      aria-label="Pagination"
      className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm"
    >
      <p className="text-muted" aria-live="polite">
        {formatInteger(first)}–{formatInteger(last)} of {formatInteger(total)}
      </p>
      <div className="flex items-center gap-2">
        <label htmlFor={sizeId} className="text-muted">
          Rows
        </label>
        <select
          id={sizeId}
          value={view.pageSize}
          onChange={(e) => onView({ ...view, pageSize: Number(e.target.value), page: 1 })}
          className="rounded-lg border border-line bg-surface px-2 py-1 text-sm text-ink"
        >
          {PAGE_SIZES.map((size) => (
            <option key={size} value={size}>
              {size}
            </option>
          ))}
        </select>
        <Button
          aria-label="Previous page"
          disabled={view.page <= 1}
          onClick={() => onView({ ...view, page: view.page - 1 })}
        >
          <ChevronLeft size={16} aria-hidden="true" />
        </Button>
        <span className="tabular text-muted">
          Page {view.page} of {totalPages}
        </span>
        <Button
          aria-label="Next page"
          disabled={view.page >= totalPages}
          onClick={() => onView({ ...view, page: view.page + 1 })}
        >
          <ChevronRight size={16} aria-hidden="true" />
        </Button>
      </div>
    </nav>
  );
}
