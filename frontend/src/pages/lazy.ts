/** Code-split pages: charting code (Recharts) is only downloaded by the pages using it. */

import { lazy } from "react";

export const DashboardPage = lazy(() =>
  import("./DashboardPage").then((m) => ({ default: m.DashboardPage })),
);
export const SystemHealthPage = lazy(() =>
  import("./SystemHealthPage").then((m) => ({ default: m.SystemHealthPage })),
);
