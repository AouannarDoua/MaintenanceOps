import type { RouteObject } from "react-router";

import { AppLayout } from "@/components/layout/AppLayout";
import {
  DashboardPage,
  HistoryPage,
  ModelInfoPage,
  PerformancePage,
  PredictionPage,
  SystemHealthPage,
} from "@/pages/lazy";
import { NotFoundPage, RouteErrorPage } from "@/pages/NotFoundPage";

export const routes: RouteObject[] = [
  {
    path: "/",
    element: <AppLayout />,
    errorElement: <RouteErrorPage />,
    children: [
      { index: true, element: <DashboardPage /> },
      { path: "predict", element: <PredictionPage /> },
      { path: "history", element: <HistoryPage /> },
      { path: "performance", element: <PerformancePage /> },
      { path: "model", element: <ModelInfoPage /> },
      { path: "system", element: <SystemHealthPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
