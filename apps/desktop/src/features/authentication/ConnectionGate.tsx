/**
 * Startup gate: verifies the backend is reachable, that an administrator exists, and
 * tries to restore a remembered session before showing the application.
 */
import { useQuery } from "@tanstack/react-query";
import { ServerCrash, ShieldAlert } from "lucide-react";
import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { BrandMark } from "@/components/domain";
import { Button, Field, Input, LoadingState } from "@/design-system";
import { api, refreshSession } from "@/services/api-client";
import { useAuth } from "@/services/auth-store";
import { isValidBackendUrl, usePreferences } from "@/services/preferences";
import { secureStorage } from "@/services/secure-storage";
import { LoginPage } from "./LoginPage";

export function CenteredCard({ children }: { children: ReactNode }) {
  return (
    <div className="flex h-full items-center justify-center bg-canvas p-6">
      <div className="w-full max-w-md rounded-lg border border-line bg-surface p-6 shadow-2">{children}</div>
    </div>
  );
}

function ServerAddressForm({ onSaved }: { onSaved: () => void }) {
  const { t } = useTranslation();
  const backendUrl = usePreferences((s) => s.backendUrl);
  const setBackendUrl = usePreferences((s) => s.setBackendUrl);
  const [value, setValue] = useState(backendUrl);
  const valid = isValidBackendUrl(value);
  return (
    <form
      className="mt-4 flex items-end gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (!valid) return;
        setBackendUrl(value);
        onSaved();
      }}
    >
      <Field label={t("connection.serverAddress")} error={valid ? null : "Enter an http:// or https:// URL"} className="flex-1">
        {(p) => <Input {...p} mono value={value} onChange={(e) => setValue(e.target.value)} />}
      </Field>
      <Button type="submit" variant="primary" disabled={!valid}>
        {t("connection.saveAndRetry")}
      </Button>
    </form>
  );
}

export function ConnectionGate({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const backendUrl = usePreferences((s) => s.backendUrl);
  const status = useAuth((s) => s.status);

  const setup = useQuery({
    queryKey: ["setup-status", backendUrl],
    queryFn: () => api<{ administrator_exists: boolean; bootstrap_instructions: string | null }>("/setup/status", { auth: false }),
    retry: 1,
  });

  const restoring = Boolean(setup.data?.administrator_exists) && status === "unknown";

  useEffect(() => {
    if (!setup.data?.administrator_exists || useAuth.getState().status !== "unknown") return;
    let cancelled = false;
    (async () => {
      const stored = await secureStorage.getRefreshToken();
      if (stored) {
        useAuth.setState({ remember: true });
        const ok = await refreshSession(stored);
        if (!ok) await secureStorage.clearRefreshToken();
      }
      if (!cancelled && useAuth.getState().status !== "signed_in") useAuth.getState().markSignedOut();
    })();
    return () => {
      cancelled = true;
    };
    // Only re-run when the server answer changes.
     
  }, [setup.data?.administrator_exists]);

  if (setup.isLoading) {
    return (
      <CenteredCard>
        <BrandMark />
        <LoadingState label={t("connection.checking")} />
      </CenteredCard>
    );
  }
  if (setup.isError) {
    return (
      <CenteredCard>
        <BrandMark />
        <div className="mt-5 flex items-start gap-3">
          <ServerCrash className="mt-0.5 shrink-0 text-danger" size={18} />
          <div>
            <h1 className="text-sm font-semibold">{t("connection.unreachableTitle")}</h1>
            <p className="mt-1 text-xs text-text-2">{t("connection.unreachableBody", { url: backendUrl })}</p>
          </div>
        </div>
        <ServerAddressForm onSaved={() => void setup.refetch()} />
        <Button className="mt-3" size="sm" variant="ghost" onClick={() => void setup.refetch()}>
          {t("common.retry")}
        </Button>
      </CenteredCard>
    );
  }
  if (setup.data && !setup.data.administrator_exists) {
    return (
      <CenteredCard>
        <BrandMark />
        <div className="mt-5 flex items-start gap-3">
          <ShieldAlert className="mt-0.5 shrink-0 text-warn" size={18} />
          <div>
            <h1 className="text-sm font-semibold">{t("connection.bootstrapTitle")}</h1>
            <p className="mt-1 text-xs text-text-2">{t("connection.bootstrapBody")}</p>
          </div>
        </div>
        <pre className="mt-3 overflow-x-auto rounded-md border border-line bg-inset p-3 font-mono text-xs text-text">
          fwc-admin create-admin --username &lt;name&gt;
        </pre>
        <Button className="mt-3" onClick={() => void setup.refetch()}>
          {t("common.retry")}
        </Button>
      </CenteredCard>
    );
  }
  if (restoring) {
    return (
      <CenteredCard>
        <BrandMark />
        <LoadingState label={t("common.loading")} />
      </CenteredCard>
    );
  }
  if (status !== "signed_in") return <LoginPage />;
  return <>{children}</>;
}
