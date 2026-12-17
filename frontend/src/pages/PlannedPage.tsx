/** Placeholder for pages delivered in a later development phase (no fake content). */

import { Construction } from "lucide-react";
import { Link } from "react-router";

import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/States";

export function PlannedPage({
  title,
  phase,
  summary,
}: {
  title: string;
  phase: number;
  summary: string;
}) {
  return (
    <>
      <PageHeader title={title} description={summary} />
      <EmptyState
        icon={<Construction size={28} />}
        title={`Delivered in phase ${phase}`}
        message="This page is not built yet. It will only show data returned by the API."
        action={
          <Link to="/" className="text-sm font-medium text-primary hover:underline">
            Back to the dashboard
          </Link>
        }
      />
    </>
  );
}
