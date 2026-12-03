import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useEffect } from "react";
import { createHashRouter, Navigate, RouterProvider } from "react-router";
import { Toaster } from "@/design-system";
import { AdministrationPage } from "@/features/administration/AdministrationPage";
import { ConnectionGate } from "@/features/authentication/ConnectionGate";
import { ComponentLibraryPage } from "@/features/component-library/ComponentLibraryPage";
import { DiagnosticWorkspace } from "@/features/diagnostics/DiagnosticWorkspace";
import { InstrumentsPage } from "@/features/instruments/InstrumentsPage";
import { OverviewPage } from "@/features/overview/OverviewPage";
import { ReportPage } from "@/features/reports/ReportPage";
import { ReportsPage } from "@/features/reports/ReportsPage";
import { SessionsPage } from "@/features/sessions/SessionsPage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { applyLanguage } from "@/i18n";
import { ApiError } from "@/services/api-client";
import { isAdministrator, useAuth } from "@/services/auth-store";
import { resolveTheme, usePreferences } from "@/services/preferences";
import { AppShell } from "./AppShell";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5_000,
      refetchOnWindowFocus: false,
      retry: (count, error) => !(error instanceof ApiError && error.status >= 400 && error.status < 500) && count < 2,
    },
  },
});

function AdminOnly({ children }: { children: ReactNode }) {
  const user = useAuth((s) => s.user);
  return isAdministrator(user) ? <>{children}</> : <Navigate to="/" replace />;
}

// Hash routing: the bundled app is served from a custom protocol inside Tauri.
const router = createHashRouter([
  {
    path: "/",
    element: <AppShell />,
    children: [
      { index: true, element: <OverviewPage /> },
      { path: "sessions", element: <SessionsPage /> },
      { path: "sessions/:sessionId", element: <DiagnosticWorkspace /> },
      { path: "reports", element: <ReportsPage /> },
      { path: "reports/:sessionId", element: <ReportPage /> },
      { path: "instruments", element: <InstrumentsPage /> },
      { path: "components", element: <ComponentLibraryPage /> },
      { path: "administration", element: <AdminOnly><AdministrationPage /></AdminOnly> },
      { path: "settings", element: <SettingsPage /> },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);

function usePreferenceEffects() {
  const theme = usePreferences((s) => s.theme);
  const language = usePreferences((s) => s.language);
  useEffect(() => {
    const apply = () => document.documentElement.setAttribute("data-theme", resolveTheme(theme));
    apply();
    if (theme !== "system") return;
    const mq = window.matchMedia("(prefers-color-scheme: light)");
    mq.addEventListener("change", apply);
    return () => mq.removeEventListener("change", apply);
  }, [theme]);
  useEffect(() => applyLanguage(language), [language]);
}

export function App() {
  usePreferenceEffects();
  return (
    <QueryClientProvider client={queryClient}>
      <ConnectionGate>
        <RouterProvider router={router} />
      </ConnectionGate>
      <Toaster />
    </QueryClientProvider>
  );
}
