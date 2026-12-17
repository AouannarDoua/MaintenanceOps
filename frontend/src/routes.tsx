import type { RouteObject } from "react-router";

import { AppLayout } from "@/components/layout/AppLayout";
import { DashboardPage, SystemHealthPage } from "@/pages/lazy";
import { NotFoundPage, RouteErrorPage } from "@/pages/NotFoundPage";
import { PlannedPage } from "@/pages/PlannedPage";

export const routes: RouteObject[] = [
  {
    path: "/",
    element: <AppLayout />,
    errorElement: <RouteErrorPage />,
    children: [
      { index: true, element: <DashboardPage /> },
      {
        path: "predict",
        element: (
          <PlannedPage
            title="Prediction"
            phase={7}
            summary="Enter the six machine readings and get a real prediction from the served model."
          />
        ),
      },
      {
        path: "history",
        element: (
          <PlannedPage
            title="Prediction History"
            phase={7}
            summary="Browse, filter and export every stored prediction."
          />
        ),
      },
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
