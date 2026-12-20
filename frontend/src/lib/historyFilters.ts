/**
 * History filters <-> URL search params. Keeping filters in the URL makes them survive a
 * reload, the browser history and a shared link.
 */

import type { HistoryFilters, Label, ProductType } from "@/api/types";

export const PAGE_SIZES = [20, 50, 100] as const;
export const DEFAULT_PAGE_SIZE = 20;

const LABELS: Label[] = ["normal", "failure_risk"];
const PRODUCTS: ProductType[] = ["L", "M", "H"];

function score(raw: string | null): number | undefined {
  if (raw === null || raw.trim() === "") return undefined;
  const value = Number(raw);
  return Number.isFinite(value) && value >= 0 && value <= 1 ? value : undefined;
}

function isoDate(raw: string | null): string | undefined {
  return raw && /^\d{4}-\d{2}-\d{2}$/.test(raw) ? raw : undefined;
}

export interface HistoryView {
  /** Filters as typed in the URL (dates are YYYY-MM-DD, UTC days). */
  filters: HistoryFilters;
  page: number;
  pageSize: number;
}

export function readHistoryView(params: URLSearchParams): HistoryView {
  const label = params.get("label");
  const product = params.get("product_type");
  const modelVersion = params.get("model_version")?.trim();
  const filters: HistoryFilters = {
    label: LABELS.includes(label as Label) ? (label as Label) : undefined,
    product_type: PRODUCTS.includes(product as ProductType) ? (product as ProductType) : undefined,
    min_score: score(params.get("min_score")),
    max_score: score(params.get("max_score")),
    date_from: isoDate(params.get("date_from")),
    date_to: isoDate(params.get("date_to")),
    model_version: modelVersion ? modelVersion.slice(0, 64) : undefined,
  };
  const page = Math.max(1, Math.floor(Number(params.get("page")) || 1));
  const size = Number(params.get("size"));
  const pageSize = (PAGE_SIZES as readonly number[]).includes(size) ? size : DEFAULT_PAGE_SIZE;
  return { filters: compact(filters), page, pageSize };
}

export function writeHistoryView(view: HistoryView): URLSearchParams {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(compact(view.filters))) params.set(key, String(value));
  if (view.page > 1) params.set("page", String(view.page));
  if (view.pageSize !== DEFAULT_PAGE_SIZE) params.set("size", String(view.pageSize));
  return params;
}

export function compact(filters: HistoryFilters): HistoryFilters {
  return Object.fromEntries(
    Object.entries(filters).filter(([, v]) => v !== undefined && v !== ""),
  ) as HistoryFilters;
}

/** Query sent to the API: whole UTC days, date_to inclusive. */
export function toApiQuery(filters: HistoryFilters): HistoryFilters {
  return compact({
    ...filters,
    date_from: filters.date_from ? `${filters.date_from}T00:00:00Z` : undefined,
    date_to: filters.date_to ? `${filters.date_to}T23:59:59.999999Z` : undefined,
  });
}

export function activeFilterCount(filters: HistoryFilters): number {
  return Object.keys(compact(filters)).length;
}
