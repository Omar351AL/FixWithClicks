/**
 * Create or edit an AI model configuration. API keys are write-only: the stored key is
 * never sent back, only its masked hint is shown.
 */
import { useQueryClient } from "@tanstack/react-query";
import { KeyRound, Search } from "lucide-react";
import { useState } from "react";
import {
  Button,
  Callout,
  Checkbox,
  Dialog,
  ErrorState,
  Field,
  Input,
  Select,
  Textarea,
  toast,
} from "@/design-system";
import { api, errorMessage } from "@/services/api-client";
import { discoverModels, qk, useProviders } from "@/services/queries";
import type { DiscoveredModel, ModelConfiguration } from "@/types/api";

interface Draft {
  provider: string;
  display_name: string;
  model_identifier: string;
  enabled: boolean;
  max_output_tokens: string;
  temperature: string;
  timeout_seconds: string;
  max_retries: string;
  api_key: string;
  clear_api_key: boolean;
  base_url: string;
  notes: string;
}

const MODEL_ID = /^[A-Za-z0-9._\-/:]{1,160}$/;

/** Client-side check only; the server enforces HTTPS and refuses private addresses. */
export function isEndpointUrl(value: string): boolean {
  try {
    const url = new URL(value.trim());
    return (url.protocol === "https:" || url.protocol === "http:") && !!url.hostname && !url.search && !url.username;
  } catch {
    return false;
  }
}

export function validateModelDraft(d: Draft, editing: boolean, requiresKey: boolean, hasKey: boolean, requiresBaseUrl = false) {
  const errors: Partial<Record<keyof Draft, string>> = {};
  if (requiresBaseUrl && !isEndpointUrl(d.base_url)) errors.base_url = "Enter the endpoint URL, e.g. https://api.example.com/v1";
  if (!d.display_name.trim()) errors.display_name = "Required";
  if (!MODEL_ID.test(d.model_identifier.trim())) errors.model_identifier = "Letters, digits and . _ - / : only";
  const tokens = Number(d.max_output_tokens);
  if (!Number.isInteger(tokens) || tokens < 64 || tokens > 65536) errors.max_output_tokens = "64 - 65536";
  if (d.temperature !== "" && (Number.isNaN(Number(d.temperature)) || Number(d.temperature) < 0 || Number(d.temperature) > 2))
    errors.temperature = "0 - 2";
  const timeout = Number(d.timeout_seconds);
  if (!Number.isInteger(timeout) || timeout < 5 || timeout > 600) errors.timeout_seconds = "5 - 600 s";
  const retries = Number(d.max_retries);
  if (!Number.isInteger(retries) || retries < 0 || retries > 5) errors.max_retries = "0 - 5";
  if (d.api_key && d.api_key.length < 8) errors.api_key = "Too short";
  const willHaveKey = d.api_key ? true : editing ? hasKey && !d.clear_api_key : false;
  if (requiresKey && d.enabled && !willHaveKey) errors.api_key = "An API key is required to enable this configuration";
  return errors;
}

export function ModelConfigurationDialog({
  open,
  onClose,
  existing,
}: {
  open: boolean;
  onClose: () => void;
  existing: ModelConfiguration | null;
}) {
  return open ? <ModelConfigurationDialogContent onClose={onClose} existing={existing} /> : null;
}

function initialDraft(existing: ModelConfiguration | null): Draft {
  return {
    provider: existing?.provider ?? "gemini",
    display_name: existing?.display_name ?? "",
    model_identifier: existing?.model_identifier ?? "",
    enabled: existing?.enabled ?? true,
    max_output_tokens: String(existing?.max_output_tokens ?? 8192),
    temperature: existing ? (existing.temperature === null || existing.temperature === undefined ? "" : String(existing.temperature)) : "0.2",
    timeout_seconds: String(existing?.timeout_seconds ?? 60),
    max_retries: String(existing?.max_retries ?? 2),
    api_key: "",
    clear_api_key: false,
    base_url: existing?.base_url ?? "",
    notes: existing?.notes ?? "",
  };
}

function ModelConfigurationDialogContent({ onClose, existing }: { onClose: () => void; existing: ModelConfiguration | null }) {
  const qc = useQueryClient();
  const providers = useProviders();
  const [draft, setDraft] = useState<Draft | null>(() => initialDraft(existing));
  const [touched, setTouched] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [discovered, setDiscovered] = useState<DiscoveredModel[] | null>(null);
  const [discovering, setDiscovering] = useState(false);

  if (!draft) return null;
  const descriptor = providers.data?.find((p) => p.kind === draft.provider);
  const requiresKey = descriptor?.requires_api_key ?? true;
  const requiresBaseUrl = descriptor?.requires_base_url ?? false;
  const supportsSampling = descriptor?.supports_sampling ?? true;
  const errors = validateModelDraft(draft, !!existing, requiresKey, !!existing?.has_api_key, requiresBaseUrl);
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setDraft((d) => (d ? { ...d, [k]: v } : d));
  const err = (k: keyof Draft) => (touched ? (errors[k] ?? null) : null);

  const discover = async () => {
    setDiscovering(true);
    try {
      const result = await discoverModels({
        provider: draft.provider,
        api_key: draft.api_key || undefined,
        base_url: requiresBaseUrl ? draft.base_url.trim() || undefined : undefined,
        configuration_id: !draft.api_key && existing ? existing.id : undefined,
      });
      if (!result.ok) toast.error("Model discovery failed", result.message);
      setDiscovered(result.models);
    } catch (e) {
      toast.error("Model discovery failed", errorMessage(e));
    } finally {
      setDiscovering(false);
    }
  };

  const save = async () => {
    setTouched(true);
    if (Object.keys(errors).length) return;
    setBusy(true);
    setError(null);
    const common = {
      display_name: draft.display_name.trim(),
      model_identifier: draft.model_identifier.trim(),
      enabled: draft.enabled,
      max_output_tokens: Number(draft.max_output_tokens),
      temperature: !supportsSampling || draft.temperature === "" ? null : Number(draft.temperature),
      ...(requiresBaseUrl ? { base_url: draft.base_url.trim() } : {}),
      timeout_seconds: Number(draft.timeout_seconds),
      max_retries: Number(draft.max_retries),
      notes: draft.notes.trim() || null,
      ...(draft.api_key ? { api_key: draft.api_key } : {}),
    };
    try {
      if (existing) {
        await api(`/admin/model-configurations/${existing.id}`, {
          method: "PATCH",
          body: { ...common, clear_api_key: draft.clear_api_key },
        });
      } else {
        await api("/admin/model-configurations", { method: "POST", body: { provider: draft.provider, ...common } });
      }
      setDraft((d) => (d ? { ...d, api_key: "" } : d));
      void qc.invalidateQueries({ queryKey: qk.adminModels });
      void qc.invalidateQueries({ queryKey: qk.models });
      void qc.invalidateQueries({ queryKey: qk.status });
      toast.ok(existing ? "Configuration updated" : "Configuration created", common.display_name);
      onClose();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open
      onClose={onClose}
      width="lg"
      title={existing ? `Edit ${existing.display_name}` : "Add model configuration"}
      description="Credentials are encrypted on the server and never displayed again."
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" loading={busy} onClick={() => void save()}>
            {existing ? "Save" : "Create"}
          </Button>
        </>
      }
    >
      <div className="grid grid-cols-2 gap-3">
        <Field label="Provider" className="col-span-2">
          {(p) => (
            <Select {...p} value={draft.provider} disabled={!!existing} onChange={(e) => set("provider", e.target.value)}>
              {(providers.data ?? []).map((pr) => (
                <option key={pr.kind} value={pr.kind} disabled={!pr.implemented}>
                  {pr.display_name}
                  {pr.implemented ? "" : " - planned, not integrated"}
                </option>
              ))}
            </Select>
          )}
        </Field>
        {descriptor && <Callout tone="info" className="col-span-2" title={descriptor.notes} />}
        {requiresBaseUrl && (
          <Field
            label="API endpoint (base URL)"
            className="col-span-2"
            error={err("base_url")}
            hint="The address before /chat/completions. Must be HTTPS; private and local addresses are refused by the server unless explicitly allowed."
          >
            {(p) => (
              <div className="flex gap-1.5">
                <Input {...p} mono placeholder="https://api.example.com/v1" value={draft.base_url} onChange={(e) => set("base_url", e.target.value)} />
                <Select
                  aria-label="Endpoint presets"
                  className="w-48"
                  value=""
                  onChange={(e) => {
                    const preset = descriptor?.base_url_presets.find((x) => x.base_url === e.target.value);
                    if (preset) {
                      set("base_url", preset.base_url);
                      if (!draft.display_name) set("display_name", preset.label);
                    }
                  }}
                >
                  <option value="">Presets...</option>
                  {(descriptor?.base_url_presets ?? []).map((x) => (
                    <option key={x.base_url} value={x.base_url}>
                      {x.label}
                    </option>
                  ))}
                </Select>
              </div>
            )}
          </Field>
        )}
        <Field label="Display name" required error={err("display_name")}>
          {(p) => <Input {...p} value={draft.display_name} onChange={(e) => set("display_name", e.target.value)} />}
        </Field>
        <Field
          label="Model identifier"
          required
          error={err("model_identifier")}
          hint={descriptor?.default_model_hint ? `For this provider: ${descriptor.default_model_hint}` : "Use Discover to list models available to your key."}
        >
          {(p) => (
            <div className="flex gap-1.5">
              <Input {...p} mono value={draft.model_identifier} onChange={(e) => set("model_identifier", e.target.value)} />
              <Button
                icon={<Search size={13} />}
                loading={discovering}
                disabled={requiresKey && !draft.api_key && !existing?.has_api_key}
                onClick={() => void discover()}
              >
                Discover
              </Button>
            </div>
          )}
        </Field>
        {discovered && (
          <div className="col-span-2 max-h-40 overflow-y-auto rounded-md border border-line bg-inset">
            {discovered.length === 0 && <p className="p-2 text-xs text-text-3">No generation models returned.</p>}
            {discovered.map((m) => (
              <button
                key={m.identifier}
                type="button"
                onClick={() => {
                  set("model_identifier", m.identifier);
                  if (!draft.display_name) set("display_name", m.display_name ?? m.identifier);
                }}
                className="flex w-full items-center justify-between gap-3 border-b border-line px-2.5 py-1.5 text-start last:border-b-0 hover:bg-hover"
              >
                <span className="font-mono text-xs">{m.identifier}</span>
                <span className="truncate text-2xs text-text-3">
                  {m.display_name}
                  {m.output_token_limit ? ` - max out ${m.output_token_limit}` : ""}
                </span>
              </button>
            ))}
          </div>
        )}
        {requiresKey && (
          <Field
            label="API key"
            className="col-span-2"
            error={err("api_key")}
            hint={
              existing?.has_api_key
                ? `Stored key: ${existing.api_key_hint}. Leave empty to keep it.`
                : "Paste your own key. It is sent once over the connection and stored encrypted."
            }
          >
            {(p) => (
              <div className="flex items-center gap-2">
                <KeyRound size={14} className="shrink-0 text-text-3" />
                <Input
                  {...p}
                  type="password"
                  autoComplete="off"
                  spellCheck={false}
                  value={draft.api_key}
                  onChange={(e) => set("api_key", e.target.value)}
                />
                {existing?.has_api_key && (
                  <Checkbox label="Remove stored key" checked={draft.clear_api_key} onChange={(e) => set("clear_api_key", e.target.checked)} />
                )}
              </div>
            )}
          </Field>
        )}
        <Field label="Max output tokens" error={err("max_output_tokens")}>
          {(p) => <Input {...p} mono inputMode="numeric" value={draft.max_output_tokens} onChange={(e) => set("max_output_tokens", e.target.value)} />}
        </Field>
        {supportsSampling ? (
          <Field label="Temperature" error={err("temperature")} hint="Empty = provider default (recommended for reasoning models)">
          {(p) => <Input {...p} mono inputMode="decimal" value={draft.temperature} onChange={(e) => set("temperature", e.target.value)} />}
        </Field>
        ) : (
          <p className="self-end pb-2 text-xs text-text-3">This provider does not use sampling parameters.</p>
        )}
        <Field label="Request timeout (s)" error={err("timeout_seconds")}>
          {(p) => <Input {...p} mono inputMode="numeric" value={draft.timeout_seconds} onChange={(e) => set("timeout_seconds", e.target.value)} />}
        </Field>
        <Field label="Retries on transient errors" error={err("max_retries")}>
          {(p) => <Input {...p} mono inputMode="numeric" value={draft.max_retries} onChange={(e) => set("max_retries", e.target.value)} />}
        </Field>
        <Field label="Notes" className="col-span-2">
          {(p) => <Textarea {...p} rows={2} value={draft.notes} onChange={(e) => set("notes", e.target.value)} />}
        </Field>
        <Checkbox className="col-span-2" label="Enabled" checked={draft.enabled} onChange={(e) => set("enabled", e.target.checked)} />
        {error && <ErrorState className="col-span-2" title={error} />}
      </div>
    </Dialog>
  );
}
