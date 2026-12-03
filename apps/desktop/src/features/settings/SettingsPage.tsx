import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import {
  Badge,
  Button,
  ErrorState,
  Field,
  Input,
  KeyValueList,
  PageHeader,
  Panel,
  SegmentedControl,
  Select,
  toast,
} from "@/design-system";
import { api, errorMessage } from "@/services/api-client";
import { useAuth } from "@/services/auth-store";
import { isValidBackendUrl, type Language, type ThemePreference, usePreferences } from "@/services/preferences";
import { useSystemStatus } from "@/services/queries";
import { secureStorage } from "@/services/secure-storage";

function ConnectionSettings() {
  const { t } = useTranslation();
  const backendUrl = usePreferences((s) => s.backendUrl);
  const setBackendUrl = usePreferences((s) => s.setBackendUrl);
  const [value, setValue] = useState(backendUrl);
  const [result, setResult] = useState<string | null>(null);
  const valid = isValidBackendUrl(value);
  const test = async () => {
    setResult(null);
    try {
      const r = await fetch(`${value.replace(/\/+$/, "")}/api/v1/health`);
      const body = (await r.json()) as { status: string; version: string };
      setResult(r.ok ? `OK - API ${body.version}` : `HTTP ${r.status}`);
    } catch {
      setResult("Unreachable");
    }
  };
  return (
    <Panel title={t("settings.connection")}>
      <div className="flex max-w-2xl items-end gap-2">
        <Field label="Server address" className="flex-1" error={valid ? null : "Enter an http:// or https:// URL"} hint="Changing the server signs you out.">
          {(p) => <Input {...p} mono value={value} onChange={(e) => setValue(e.target.value)} />}
        </Field>
        <Button onClick={() => void test()} disabled={!valid}>
          {t("settings.testConnection")}
        </Button>
        <Button
          variant="primary"
          disabled={!valid || value === backendUrl}
          onClick={async () => {
            setBackendUrl(value);
            await useAuth.getState().signOut();
          }}
        >
          {t("common.save")}
        </Button>
      </div>
      {result && <p className="mt-2 font-mono text-xs text-text-2">{result}</p>}
    </Panel>
  );
}

function AccountSettings() {
  const { t } = useTranslation();
  const user = useAuth((s) => s.user);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const change = useMutation({
    mutationFn: () => api("/auth/change-password", { method: "POST", body: { current_password: current, new_password: next } }),
    onSuccess: async () => {
      toast.ok(t("settings.passwordChanged"));
      await useAuth.getState().signOut();
    },
  });
  return (
    <Panel title={t("settings.account")}>
      <KeyValueList
        items={[
          ["Name", user?.display_name],
          ["Username", <span className="font-mono">{user?.username}</span>],
          ["Role", <Badge>{user?.role}</Badge>],
          ["Remembered sign-in", secureStorage.available() ? "OS credential store" : "Not available in browser preview"],
        ]}
      />
      <form
        className="mt-4 flex max-w-2xl flex-wrap items-end gap-2 border-t border-line pt-3"
        onSubmit={(e) => {
          e.preventDefault();
          change.mutate();
        }}
      >
        <Field label={t("settings.currentPassword")} className="w-56">
          {(p) => <Input {...p} type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />}
        </Field>
        <Field label={t("settings.newPassword")} hint="At least 12 characters" className="w-56">
          {(p) => <Input {...p} type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />}
        </Field>
        <Button type="submit" loading={change.isPending} disabled={!current || next.length < 12}>
          {t("settings.changePassword")}
        </Button>
        {change.isError && <ErrorState className="w-full" title={errorMessage(change.error)} />}
      </form>
    </Panel>
  );
}

export function SettingsPage() {
  const { t } = useTranslation();
  const prefs = usePreferences();
  const status = useSystemStatus();
  return (
    <div className="flex flex-col gap-3 p-5">
      <PageHeader title={t("settings.title")} description={t("settings.description")} />
      <Panel title={t("settings.appearance")}>
        <div className="flex flex-col gap-4">
          <div className="flex items-center gap-4">
            <span className="w-48 text-xs text-text-2">{t("settings.theme")}</span>
            <SegmentedControl<ThemePreference>
              ariaLabel={t("settings.theme")}
              value={prefs.theme}
              onChange={prefs.setTheme}
              options={[
                { value: "dark", label: t("settings.themeDark") },
                { value: "light", label: t("settings.themeLight") },
                { value: "system", label: t("settings.themeSystem") },
              ]}
            />
          </div>
          <div className="flex items-start gap-4">
            <span className="w-48 pt-2 text-xs text-text-2">{t("settings.language")}</span>
            <div>
              <Select aria-label={t("settings.language")} className="w-56" value={prefs.language} onChange={(e) => prefs.setLanguage(e.target.value as Language)}>
                <option value="en">English</option>
                <option value="ar">العربية (partial)</option>
              </Select>
              <p className="mt-1 text-2xs text-text-3">{t("settings.languageHint")}</p>
            </div>
          </div>
          <div className="flex items-center gap-4">
            <span className="w-48 text-xs text-text-2">{t("settings.instructionLanguage")}</span>
            <Select
              aria-label={t("settings.instructionLanguage")}
              className="w-56"
              value={prefs.defaultInstructionLanguage}
              onChange={(e) => prefs.setDefaultInstructionLanguage(e.target.value as Language)}
            >
              <option value="en">English</option>
              <option value="ar">العربية (Arabic)</option>
            </Select>
          </div>
        </div>
      </Panel>
      <ConnectionSettings />
      <AccountSettings />
      <Panel title={t("settings.about")}>
        <KeyValueList
          items={[
            ["Desktop", <span className="font-mono">0.1.0</span>],
            ["Backend API", <span className="font-mono">{status.data?.version ?? "-"}</span>],
            ["Diagnostic prompt", <span className="font-mono">{status.data?.prompt_version ?? "-"}</span>],
          ]}
        />
      </Panel>
    </div>
  );
}
