import {
  Activity,
  Boxes,
  Cpu,
  FileText,
  Gauge,
  LayoutGrid,
  ListChecks,
  LogOut,
  Moon,
  Settings2,
  Shield,
  Sun,
} from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { NavLink, Outlet, useMatch } from "react-router";
import { BrandMark } from "@/components/domain";
import { cx, IconButton } from "@/design-system";
import { isAdministrator, useAuth } from "@/services/auth-store";
import { ENVIRONMENT_LABEL, resolveTheme, usePreferences } from "@/services/preferences";
import { useSystemStatus } from "@/services/queries";
import { api } from "@/services/api-client";

function NavItem({ to, icon, label, end }: { to: string; icon: ReactNode; label: string; end?: boolean }) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        cx(
          "flex h-8 items-center gap-2.5 rounded-md px-2.5 text-[13px] transition-colors",
          isActive
            ? "bg-accent-soft font-medium text-text shadow-[inset_2px_0_0_var(--accent)]"
            : "text-text-2 hover:bg-hover hover:text-text",
        )
      }
    >
      <span className="text-text-3 [.active_&]:text-accent">{icon}</span>
      {label}
    </NavLink>
  );
}

function SectionLabel({ children }: { children: ReactNode }) {
  return <div className="px-2.5 pb-1 pt-4 text-2xs font-semibold uppercase tracking-wider text-text-3">{children}</div>;
}

export function AppShell() {
  const { t } = useTranslation();
  const user = useAuth((s) => s.user);
  const refreshToken = useAuth((s) => s.refreshToken);
  const signOut = useAuth((s) => s.signOut);
  const theme = usePreferences((s) => s.theme);
  const backendUrl = usePreferences((s) => s.backendUrl);
  const setTheme = usePreferences((s) => s.setTheme);
  const status = useSystemStatus();
  const inWorkspace = useMatch("/sessions/:id");
  const dark = resolveTheme(theme) === "dark";

  const onSignOut = async () => {
    if (refreshToken) {
      try {
        await api("/auth/logout", { method: "POST", body: { refresh_token: refreshToken } });
      } catch {
        /* sign out locally even if the server is unreachable */
      }
    }
    await signOut();
  };

  return (
    <div className="flex h-full">
      <aside className="flex w-56 shrink-0 flex-col border-e border-line bg-surface">
        <div className="flex h-12 items-center border-b border-line px-3">
          <BrandMark />
        </div>
        <nav aria-label="Primary" className="flex-1 overflow-y-auto px-2 py-2">
          <SectionLabel>{t("nav.workspace")}</SectionLabel>
          <NavItem to="/" end icon={<LayoutGrid size={15} />} label={t("nav.overview")} />
          <NavItem to="/sessions" icon={<Activity size={15} />} label={inWorkspace ? t("nav.diagnostics") : t("nav.sessions")} />
          <NavItem to="/reports" icon={<FileText size={15} />} label={t("nav.reports")} />
          <SectionLabel>{t("nav.system")}</SectionLabel>
          <NavItem to="/instruments" icon={<Gauge size={15} />} label={t("nav.instruments")} />
          <NavItem to="/components" icon={<Cpu size={15} />} label={t("nav.components")} />
          {isAdministrator(user) && (
            <NavItem to="/administration" icon={<Shield size={15} />} label={t("nav.administration")} />
          )}
          <NavItem to="/settings" icon={<Settings2 size={15} />} label={t("nav.settings")} />
        </nav>
        <div className="border-t border-line p-2">
          <div className="flex items-center gap-2 rounded-md px-1.5 py-1">
            <div
              aria-hidden
              className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-hover font-mono text-2xs uppercase text-text-2"
            >
              {user?.display_name.slice(0, 2)}
            </div>
            <div className="min-w-0 flex-1 leading-tight">
              <div className="truncate text-xs font-medium">{user?.display_name}</div>
              <div className="truncate text-2xs capitalize text-text-3">{user?.role}</div>
            </div>
            <IconButton label={dark ? "Switch to light theme" : "Switch to dark theme"} onClick={() => setTheme(dark ? "light" : "dark")}>
              {dark ? <Sun size={14} /> : <Moon size={14} />}
            </IconButton>
            <IconButton label={t("common.signOut")} onClick={() => void onSignOut()}>
              <LogOut size={14} />
            </IconButton>
          </div>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center justify-between gap-4 border-b border-line bg-surface px-4">
          <div className="flex items-center gap-3 text-xs text-text-2">
            <span className="flex items-center gap-1.5">
              <span className={cx("h-2 w-2 rounded-full", status.isError ? "bg-danger" : "bg-ok")} />
              {status.isError ? t("connection.offline") : t("connection.online")}
            </span>
            <span className="text-line-strong">|</span>
            <span className="font-mono text-2xs text-text-3" title={backendUrl}>
              {ENVIRONMENT_LABEL} - {backendUrl.replace(/^https?:\/\//, "")}
            </span>
            {status.data && <span className="font-mono text-2xs text-text-3">API {status.data.version}</span>}
          </div>
          <div className="flex items-center gap-2 text-xs text-text-2">
            <Boxes size={14} className="text-text-3" />
            <span className="text-text-3">{t("overview.defaultModel")}:</span>
            <span className="font-medium text-text">
              {status.data?.default_model?.display_name ?? t("overview.noDefaultModel")}
            </span>
            {status.data?.default_model && (
              <span className="font-mono text-2xs text-text-3">{status.data.default_model.model_identifier}</span>
            )}
            <ListChecks size={14} className="ms-3 text-text-3" />
            <span className="text-text-3">{t("overview.activeSessions")}:</span>
            <span className="font-mono tabular text-text">{status.data?.active_sessions ?? "-"}</span>
          </div>
        </header>
        <main className="min-h-0 flex-1 overflow-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
