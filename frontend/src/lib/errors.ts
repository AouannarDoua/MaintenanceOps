import { ApiError } from "@/api/client";

/** Title + message for any error thrown while loading data. */
export function describeError(error: unknown): { title: string; message: string } {
  if (error instanceof ApiError) {
    if (error.kind === "network") return { title: "API unreachable", message: error.message };
    if (error.kind === "timeout") return { title: "Request timed out", message: error.message };
    if (error.code === "model_not_ready") {
      return { title: "Model not ready", message: error.message };
    }
    return { title: `Request failed (${error.status ?? error.code})`, message: error.message };
  }
  return { title: "Unexpected error", message: "Something went wrong while loading this data." };
}
