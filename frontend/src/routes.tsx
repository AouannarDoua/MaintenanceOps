import type { RouteObject } from "react-router";

import { AppLayout } from "@/components/layout/AppLayout";
import { DashboardPage, HistoryPage, PredictionPage, SystemHealthPage } from "@/pages/lazy";
import { NotFoundPage, RouteErrorPage } from "@/pages/NotFoundPage";
import { PlannedPage } from "@/pages/PlannedPage";

export const routes: RouteObject[] = [
  {
    path: "/",
    element: <AppLayout />,
    errorElement: <RouteErrorPage />,
    children: [
      { index: true, element: <DashboardPage /> },
      { path: "predict", element: <PredictionPage /> },
      { path: "history", element: <HistoryPage /> },
      {
        path: "performance",
        element: (
          <PlannedPage
            title="Model Performance"
            phase={8}
            summary="Validation metrics, confusion matrix, ROC / PR curves and model comparison."
          />
        ),
      },
      {
        path: "model",
        element: (
          <PlannedPage
            title="Model Information"
            phase={8}
            summary="Model Card, versions, configuration and traceability identifiers."
          />
        ),
      },
      { path: "system", element: <SystemHealthPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
