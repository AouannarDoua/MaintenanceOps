import { SearchX } from "lucide-react";
import { Link, isRouteErrorResponse, useRouteError } from "react-router";

import { EmptyState } from "@/components/states/States";

export function NotFoundPage() {
  return (
    <EmptyState
      icon={<SearchX size={28} />}
      title="Page not found"
      message="The address does not match any page of MaintenanceOps."
      action={
        <Link to="/" className="text-sm font-medium text-primary hover:underline">
          Go to the dashboard
        </Link>
      }
    />
  );
}

/** Last-resort boundary: a rendering error never leaves a blank screen. */
export function RouteErrorPage() {
  const error = useRouteError();
  const message = isRouteErrorResponse(error)
    ? `${error.status} ${error.statusText}`
    : error instanceof Error
      ? error.message
      : "Unknown error";
  return (
    <div className="mx-auto max-w-xl p-8">
      <EmptyState
        title="Something went wrong"
        message={message}
        action={
          <a href="/" className="text-sm font-medium text-primary hover:underline">
            Reload the application
          </a>
        }
      />
    </div>
  );
}
