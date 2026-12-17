/** Code-split pages: charting code (Recharts) is only downloaded by the pages using it. */

import { lazy } from "react";

export const DashboardPage = lazy(() =>
  import("./DashboardPage").then((m) => ({ default: m.DashboardPage })),
);
export const PredictionPage = lazy(() =>
  import("./PredictionPage").then((m) => ({ default: m.PredictionPage })),
);
export const HistoryPage = lazy(() =>
  import("./HistoryPage").then((m) => ({ default: m.HistoryPage })),
);
export const PerformancePage = lazy(() =>
  import("./PerformancePage").then((m) => ({ default: m.PerformancePage })),
);
export const ModelInfoPage = lazy(() =>
  import("./ModelInfoPage").then((m) => ({ default: m.ModelInfoPage })),
);
export const SystemHealthPage = lazy(() =>
  import("./SystemHealthPage").then((m) => ({ default: m.SystemHealthPage })),
);
