/** TanStack Query hooks: one per API resource, with shared keys and refresh policies. */

import { QueryClient, useQuery } from "@tanstack/react-query";

import { config } from "@/config";

import { ApiError, apiRequest } from "./client";
import type {
  HealthResponse,
  ModelCard,
  PredictionPage,
  PredictionStats,
  ReadyResponse,
  SystemInfo,
} from "./types";

export const queryKeys = {
  health: ["health"] as const,
  ready: ["ready"] as const,
  systemInfo: ["system-info"] as const,
  modelCard: ["model-card"] as const,
  stats: (days: number) => ["predictions", "stats", days] as const,
  recent: (limit: number) => ["predictions", "recent", limit] as const,
};

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 10_000,
        retry: (failureCount, error) =>
          failureCount < 1 && (!(error instanceof ApiError) || error.retryable),
      },
    },
  });
}

export function useHealth() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: ({ signal }) => apiRequest<HealthResponse>("/health", { signal }),
    refetchInterval: config.healthRefreshMs,
  });
}

export function useReady() {
  return useQuery({
    queryKey: queryKeys.ready,
    // 503 is a valid answer here: the API is up but the model is not ready.
    queryFn: ({ signal }) => apiRequest<ReadyResponse>("/ready", { signal, acceptStatuses: [503] }),
    refetchInterval: config.healthRefreshMs,
  });
}

export function useSystemInfo() {
  return useQuery({
    queryKey: queryKeys.systemInfo,
    queryFn: ({ signal }) => apiRequest<SystemInfo>("/system/info", { signal }),
    refetchInterval: config.healthRefreshMs,
  });
}

export function useModelCard() {
  return useQuery({
    queryKey: queryKeys.modelCard,
    queryFn: ({ signal }) => apiRequest<ModelCard>("/model-card", { signal }),
    staleTime: 60_000,
  });
}

export function usePredictionStats(days: number) {
  return useQuery({
    queryKey: queryKeys.stats(days),
    queryFn: ({ signal }) =>
      apiRequest<PredictionStats>("/predictions/stats", { signal, query: { days } }),
    refetchInterval: 30_000,
  });
}

export function useRecentPredictions(limit = 5) {
  return useQuery({
    queryKey: queryKeys.recent(limit),
    queryFn: ({ signal }) =>
      apiRequest<PredictionPage>("/predictions", { signal, query: { limit } }),
    refetchInterval: 30_000,
  });
}
