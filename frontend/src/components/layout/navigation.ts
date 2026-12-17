import {
  Activity,
  BarChart3,
  FileText,
  History,
  LayoutDashboard,
  type LucideIcon,
  Zap,
} from "lucide-react";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  /** Development phase that delivers the page; undefined once it is available. */
  plannedPhase?: number;
}

export const NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/predict", label: "Prediction", icon: Zap, plannedPhase: 7 },
  { to: "/history", label: "Prediction History", icon: History, plannedPhase: 7 },
  { to: "/performance", label: "Model Performance", icon: BarChart3, plannedPhase: 8 },
  { to: "/model", label: "Model Information", icon: FileText, plannedPhase: 8 },
  { to: "/system", label: "System Health", icon: Activity },
];
