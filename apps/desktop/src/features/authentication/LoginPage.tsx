import { useState } from "react";
import { useTranslation } from "react-i18next";
import { BrandMark } from "@/components/domain";
import { Button, Checkbox, ErrorState, Field, Input } from "@/design-system";
import { api, errorMessage } from "@/services/api-client";
import { useAuth } from "@/services/auth-store";
import { usePreferences } from "@/services/preferences";
import { secureStorage } from "@/services/secure-storage";
import type { TokenResponse } from "@/types/api";
import { CenteredCard } from "./ConnectionGate";

export function LoginPage() {
  const { t } = useTranslation();
  const applyTokens = useAuth((s) => s.applyTokens);
  const backendUrl = usePreferences((s) => s.backendUrl);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const canRemember = secureStorage.available();

  const submit = async () => {
    if (!username.trim() || !password) {
      setError(t("auth.required"));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const tokens = await api<TokenResponse>("/auth/login", {
        method: "POST",
        auth: false,
        body: { username: username.trim(), password },
      });
      setPassword("");
      await applyTokens(tokens, remember && canRemember);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <CenteredCard>
      <BrandMark />
      <h1 className="mt-6 text-base font-semibold">{t("auth.signInTitle")}</h1>
      <p className="text-xs text-text-2">{t("auth.signInSubtitle")}</p>
      <form
        className="mt-4 flex flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
        noValidate
      >
        <Field label={t("auth.username")} required>
          {(p) => (
            <Input {...p} autoComplete="username" autoFocus value={username} onChange={(e) => setUsername(e.target.value)} />
          )}
        </Field>
        <Field label={t("auth.password")} required>
          {(p) => (
            <Input
              {...p}
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          )}
        </Field>
        <div>
          <Checkbox
            label={t("auth.remember")}
            checked={remember}
            disabled={!canRemember}
            onChange={(e) => setRemember(e.target.checked)}
          />
          <p className="ms-5.5 mt-0.5 text-2xs text-text-3">
            {canRemember ? t("auth.rememberHint") : t("auth.rememberUnavailable")}
          </p>
        </div>
        {error && <ErrorState title={error} />}
        <Button type="submit" variant="primary" loading={busy}>
          {t("auth.signIn")}
        </Button>
      </form>
      <p className="mt-4 border-t border-line pt-3 font-mono text-2xs text-text-3">
        {t("auth.server")}: {backendUrl}
      </p>
    </CenteredCard>
  );
}
