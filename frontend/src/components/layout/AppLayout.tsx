/** Application shell: sidebar (drawer on small screens), top bar, content, disclaimer. */

import { Cog, Menu, Monitor, Moon, Sun, X } from "lucide-react";
import { Suspense, useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router";

import { type ThemeChoice, useTheme } from "@/lib/theme";

import { LoadingState } from "@/components/states/States";
import { cx } from "@/lib/cx";

import { Button } from "../ui/primitives";
import { NAV_ITEMS } from "./navigation";
import { ServiceStatus } from "./ServiceStatus";

function Brand() {
  return (
    <div className="flex items-center gap-2.5 px-2">
      <span className="grid size-8 place-items-center rounded-lg bg-primary text-white">
        <Cog size={18} aria-hidden="true" />
      </span>
      <div className="leading-tight">
        <p className="text-sm font-semibold text-ink">MaintenanceOps</p>
        <p className="text-xs text-muted">Predictive maintenance</p>
      </div>
    </div>
  );
}

function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav aria-label="Main" className="mt-6 flex flex-col gap-1">
      {NAV_ITEMS.map(({ to, label, icon: Icon, plannedPhase }) => (
        <NavLink
          key={to}
          to={to}
          end={to === "/"}
          onClick={onNavigate}
          className={({ isActive }) =>
            cx(
              "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
              "focus-visible:outline-2 focus-visible:outline-primary",
              isActive
                ? "bg-primary-soft text-primary"
                : "text-muted hover:bg-surface-2 hover:text-ink",
            )
          }
        >
          <Icon size={18} aria-hidden="true" />
          <span className="flex-1">{label}</span>
          {plannedPhase && (
            <span className="rounded bg-surface-2 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-muted">
              Soon
            </span>
          )}
        </NavLink>
      ))}
    </nav>
  );
}

const THEME_OPTIONS: { value: ThemeChoice; label: string; Icon: typeof Sun }[] = [
  { value: "light", label: "Light theme", Icon: Sun },
  { value: "dark", label: "Dark theme", Icon: Moon },
  { value: "system", label: "System theme", Icon: Monitor },
];

function ThemeSwitcher() {
  const { choice, select } = useTheme();
  return (
    <div role="group" aria-label="Theme" className="flex rounded-lg border border-line p-0.5">
      {THEME_OPTIONS.map(({ value, label, Icon }) => (
        <button
          key={value}
          type="button"
          aria-label={label}
          aria-pressed={choice === value}
          title={label}
          onClick={() => select(value)}
          className={cx(
            "rounded-md p-1.5 transition-colors focus-visible:outline-2 focus-visible:outline-primary",
            choice === value ? "bg-surface-2 text-ink" : "text-muted hover:text-ink",
          )}
        >
          <Icon size={15} aria-hidden="true" />
        </button>
      ))}
    </div>
  );
}

export function AppLayout() {
  const [drawerOpen, setDrawerOpen] = useState(false);
  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && setDrawerOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawerOpen]);

  return (
    <div className="min-h-screen lg:pl-64">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-surface focus:px-3 focus:py-2"
      >
        Skip to content
      </a>

      <aside className="fixed inset-y-0 left-0 hidden w-64 border-r border-line bg-surface px-3 py-5 lg:block">
        <Brand />
        <SidebarNav />
      </aside>

      {drawerOpen && (
        <div
          className="fixed inset-0 z-40 lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation"
        >
          <button
            type="button"
            aria-label="Close navigation"
            className="absolute inset-0 bg-black/40"
            onClick={() => setDrawerOpen(false)}
          />
          <div className="relative h-full w-72 max-w-[85vw] bg-surface px-3 py-5 shadow-xl">
            <div className="flex items-center justify-between">
              <Brand />
              <Button
                variant="ghost"
                aria-label="Close navigation"
                onClick={() => setDrawerOpen(false)}
              >
                <X size={18} aria-hidden="true" />
              </Button>
            </div>
            <SidebarNav onNavigate={() => setDrawerOpen(false)} />
          </div>
        </div>
      )}

      <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-line bg-surface/90 px-4 backdrop-blur sm:px-6">
        <Button
          variant="ghost"
          className="lg:hidden"
          aria-label="Open navigation"
          onClick={() => setDrawerOpen(true)}
        >
          <Menu size={18} aria-hidden="true" />
        </Button>
        <div className="hidden sm:block lg:hidden">
          <p className="text-sm font-semibold text-ink">MaintenanceOps</p>
        </div>
        <div className="ml-auto flex items-center gap-2 sm:gap-3">
          <ServiceStatus />
          <ThemeSwitcher />
        </div>
      </header>

      <main id="main" className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:py-8">
        <Suspense fallback={<LoadingState label="Loading page" lines={4} />}>
          <Outlet />
        </Suspense>
      </main>

      <footer className="mx-auto max-w-7xl px-4 pb-8 text-xs text-muted sm:px-6">
        Academic prototype trained on the synthetic AI4I 2020 dataset (UCI). Risk scores are model
        scores, not calibrated failure probabilities; a human decides.
      </footer>
    </div>
  );
}
