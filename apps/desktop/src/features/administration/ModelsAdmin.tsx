import { useMutation, useQueryClient } from "@tanstack/react-query";
import { History, Pencil, Plug, Plus, Star, Trash2 } from "lucide-react";
import { useState } from "react";
import {
  Badge,
  Button,
  DataTable,
  Dialog,
  EmptyState,
  ErrorState,
  IconButton,
  LoadingState,
  Panel,
  toast,
} from "@/design-system";
import { api, errorMessage } from "@/services/api-client";
import { qk, useAdminModels, useProviderCalls, useRevisions, useUsage } from "@/services/queries";
import type { ModelConfiguration, ProviderCall, UsageSummary } from "@/types/api";
import { formatDateTime, formatNumber, humanize } from "@/utilities/format";
import { ModelConfigurationDialog } from "./ModelConfigurationDialog";

function RevisionsDialog({ cfg, onClose }: { cfg: ModelConfiguration | null; onClose: () => void }) {
  const revisions = useRevisions(cfg?.id ?? null);
  return (
    <Dialog open={!!cfg} onClose={onClose} width="lg" title={`Configuration history - ${cfg?.display_name ?? ""}`}>
      {revisions.isLoading ? (
        <LoadingState />
      ) : (
        <ol className="flex flex-col gap-2">
          {(revisions.data ?? []).map((r) => (
            <li key={r.revision} className="rounded-md border border-line bg-inset p-2.5">
              <div className="flex items-center gap-2 text-xs">
                <span className="font-mono text-text-3">r{r.revision}</span>
                <Badge>{humanize(r.change_type)}</Badge>
                <span className="text-text-2">{r.changed_by}</span>
                <span className="ms-auto text-text-3">{formatDateTime(r.changed_at)}</span>
              </div>
              <pre className="mt-2 overflow-x-auto font-mono text-2xs text-text-2">{JSON.stringify(r.snapshot, null, 1)}</pre>
            </li>
          ))}
        </ol>
      )}
    </Dialog>
  );
}

export function ModelsAdmin() {
  const qc = useQueryClient();
  const models = useAdminModels();
  const usage = useUsage();
  const calls = useProviderCalls();
  const [editing, setEditing] = useState<ModelConfiguration | null>(null);
  const [creating, setCreating] = useState(false);
  const [history, setHistory] = useState<ModelConfiguration | null>(null);
  const [deleting, setDeleting] = useState<ModelConfiguration | null>(null);

  const refresh = () => {
    void qc.invalidateQueries({ queryKey: qk.adminModels });
    void qc.invalidateQueries({ queryKey: qk.models });
    void qc.invalidateQueries({ queryKey: qk.status });
    void qc.invalidateQueries({ queryKey: qk.providerCalls });
    void qc.invalidateQueries({ queryKey: qk.usage });
  };

  const test = useMutation({
    mutationFn: ({ id, generate }: { id: string; generate: boolean }) =>
      api<{ ok: boolean; message: string }>(`/admin/model-configurations/${id}/test`, { method: "POST", body: { generate } }),
    onSuccess: (r) => (r.ok ? toast.ok("Connection test passed", r.message) : toast.error("Connection test failed", r.message)),
    onError: (e) => toast.error("Connection test failed", errorMessage(e)),
    onSettled: refresh,
  });
  const setDefault = useMutation({
    mutationFn: (id: string) => api(`/admin/model-configurations/${id}/set-default`, { method: "POST" }),
    onSuccess: () => toast.ok("Default model updated"),
    onError: (e) => toast.error("Could not set default", errorMessage(e)),
    onSettled: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: string) => api(`/admin/model-configurations/${id}`, { method: "DELETE" }),
    onSuccess: () => toast.ok("Configuration removed"),
    onError: (e) => toast.error("Could not remove configuration", errorMessage(e)),
    onSettled: refresh,
  });

  const nameFor = (id: string | null) => models.data?.find((m) => m.id === id)?.display_name ?? "-";

  return (
    <div className="flex flex-col gap-3">
      <Panel
        title="Model configurations"
        flush
        actions={
          <Button size="sm" variant="primary" icon={<Plus size={13} />} onClick={() => setCreating(true)}>
            Add configuration
          </Button>
        }
      >
        {models.isLoading ? (
          <LoadingState />
        ) : models.isError ? (
          <div className="p-3">
            <ErrorState title={errorMessage(models.error)} />
          </div>
        ) : (
          <DataTable
            caption="Model configurations"
            rows={models.data ?? []}
            rowKey={(m) => m.id}
            empty={<EmptyState title="No AI models configured" description="Add a Gemini configuration with your API key, or the deterministic mock provider for testing." />}
            columns={[
              {
                key: "name",
                header: "Configuration",
                cell: (m) => (
                  <div className="py-1">
                    <div className="flex items-center gap-1.5 font-medium">
                      {m.display_name}
                      {m.is_default && <Badge tone="accent">Default</Badge>}
                      {!m.enabled && <Badge>Disabled</Badge>}
                    </div>
                    <div className="text-xs text-text-3">{m.provider_display_name}</div>
                  </div>
                ),
              },
              {
                key: "model",
                header: "Model",
                cell: (m) => (
                  <div>
                    <div className="font-mono text-xs">{m.model_identifier}</div>
                    {m.base_url && <div className="font-mono text-2xs text-text-3">{m.base_url}</div>}
                  </div>
                ),
              },
              {
                key: "key",
                header: "Credential",
                cell: (m) =>
                  m.has_api_key ? (
                    <span className="font-mono text-xs">{m.api_key_hint}</span>
                  ) : (
                    <span className="text-xs text-text-3">None</span>
                  ),
              },
              {
                key: "limits",
                header: "Limits",
                cell: (m) => (
                  <span className="font-mono text-2xs text-text-2">
                    {m.max_output_tokens} tok / {m.timeout_seconds}s / {m.max_retries}x
                  </span>
                ),
              },
              {
                key: "test",
                header: "Last test",
                cell: (m) =>
                  m.last_test_outcome ? (
                    <Badge tone={m.last_test_outcome === "success" ? "ok" : "danger"} title={m.last_test_message ?? undefined}>
                      {m.last_test_outcome} - {formatDateTime(m.last_test_at)}
                    </Badge>
                  ) : (
                    <span className="text-xs text-text-3">Never</span>
                  ),
              },
              {
                key: "actions",
                header: "",
                cell: (m) => (
                  <div className="flex justify-end gap-0.5">
                    <Button size="sm" variant="ghost" icon={<Plug size={13} />} loading={test.isPending && test.variables?.id === m.id && !test.variables.generate} onClick={() => test.mutate({ id: m.id, generate: false })}>
                      Test
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      title="Sends a one-line prompt; consumes a few tokens"
                      loading={test.isPending && test.variables?.id === m.id && test.variables.generate}
                      onClick={() => test.mutate({ id: m.id, generate: true })}
                    >
                      Test generation
                    </Button>
                    <IconButton label="Set as default" disabled={m.is_default || !m.enabled} onClick={() => setDefault.mutate(m.id)}>
                      <Star size={14} />
                    </IconButton>
                    <IconButton label="History" onClick={() => setHistory(m)}>
                      <History size={14} />
                    </IconButton>
                    <IconButton label="Edit" onClick={() => setEditing(m)}>
                      <Pencil size={14} />
                    </IconButton>
                    <IconButton label="Remove" onClick={() => setDeleting(m)}>
                      <Trash2 size={14} />
                    </IconButton>
                  </div>
                ),
              },
            ]}
          />
        )}
      </Panel>

      <div className="grid grid-cols-1 gap-3 2xl:grid-cols-2">
        <Panel title="Usage by model" flush>
          <DataTable
            rows={usage.data ?? []}
            rowKey={(u: UsageSummary) => `${u.configuration_id}-${u.model_identifier}`}
            empty={<EmptyState title="No provider calls yet" className="py-6" />}
            columns={[
              { key: "m", header: "Model", cell: (u: UsageSummary) => <span className="font-mono text-xs">{u.model_identifier}</span> },
              { key: "c", header: "Calls", numeric: true, cell: (u: UsageSummary) => formatNumber(u.calls) },
              { key: "e", header: "Errors", numeric: true, cell: (u: UsageSummary) => <span className={u.errors ? "text-danger" : ""}>{formatNumber(u.errors)}</span> },
              { key: "i", header: "Input tok", numeric: true, cell: (u: UsageSummary) => formatNumber(u.input_tokens) },
              { key: "o", header: "Output tok", numeric: true, cell: (u: UsageSummary) => formatNumber(u.output_tokens) },
            ]}
          />
        </Panel>
        <Panel title="Recent provider calls" flush>
          <DataTable
            rows={calls.data ?? []}
            rowKey={(c: ProviderCall) => c.id}
            empty={<EmptyState title="No provider calls yet" className="py-6" />}
            columns={[
              { key: "t", header: "Time", cell: (c: ProviderCall) => <span className="text-xs text-text-2">{formatDateTime(c.started_at)}</span> },
              { key: "cfg", header: "Configuration", cell: (c: ProviderCall) => <span className="text-xs">{nameFor(c.configuration_id)}</span> },
              { key: "p", header: "Purpose", cell: (c: ProviderCall) => <span className="text-xs">{humanize(c.purpose)}</span> },
              {
                key: "o",
                header: "Outcome",
                cell: (c: ProviderCall) =>
                  c.outcome === "success" ? (
                    <Badge tone="ok">ok</Badge>
                  ) : (
                    <Badge tone="danger" title={c.error_message ?? undefined}>{c.error_kind}</Badge>
                  ),
              },
              { key: "d", header: "ms", numeric: true, cell: (c: ProviderCall) => <span className="font-mono text-xs">{c.duration_ms}</span> },
            ]}
          />
        </Panel>
      </div>

      <ModelConfigurationDialog open={creating || !!editing} existing={editing} onClose={() => { setCreating(false); setEditing(null); }} />
      <RevisionsDialog cfg={history} onClose={() => setHistory(null)} />
      <Dialog
        open={!!deleting}
        onClose={() => setDeleting(null)}
        width="sm"
        title="Remove configuration"
        footer={
          <>
            <Button onClick={() => setDeleting(null)}>Cancel</Button>
            <Button
              variant="danger"
              onClick={() => {
                if (deleting) remove.mutate(deleting.id);
                setDeleting(null);
              }}
            >
              Remove
            </Button>
          </>
        }
      >
        <p className="text-[13px] text-text-2">
          Remove <span className="font-medium text-text">{deleting?.display_name}</span> and its stored credential? Existing sessions keep their recorded model name; sessions that still use it will stop with an error.
        </p>
      </Dialog>
    </div>
  );
}
