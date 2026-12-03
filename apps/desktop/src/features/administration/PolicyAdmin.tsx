import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { ChangeEvent } from "react";
import { useState } from "react";
import {
  Button,
  Callout,
  Checkbox,
  ErrorState,
  Field,
  Input,
  LoadingState,
  Panel,
  Select,
  toast,
} from "@/design-system";
import { api, errorMessage } from "@/services/api-client";
import { qk, useAdminModels, usePolicy } from "@/services/queries";
import type { DiagnosticPolicy } from "@/types/api";

export function PolicyAdmin() {
  const policy = usePolicy();
  if (!policy.data) return <LoadingState />;
  return <PolicyForm key={JSON.stringify(policy.data)} initial={policy.data} />;
}

function PolicyForm({ initial }: { initial: DiagnosticPolicy }) {
  const qc = useQueryClient();
  const models = useAdminModels();
  const [draft, setDraft] = useState<DiagnosticPolicy>(initial);
  const [error, setError] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (body: DiagnosticPolicy) => api<DiagnosticPolicy>("/admin/policy", { method: "PUT", body }),
    onSuccess: () => {
      setError(null);
      toast.ok("Session policy saved");
      void qc.invalidateQueries({ queryKey: qk.policy });
    },
    onError: (e) => setError(errorMessage(e)),
  });
  const num = (k: keyof DiagnosticPolicy) => (e: ChangeEvent<HTMLInputElement>) =>
    setDraft({ ...draft, [k]: Number(e.target.value) });
  return (
    <Panel title="Diagnostic session budgets and fallback">
      <div className="grid max-w-3xl grid-cols-2 gap-3">
        <Field label="Max model turns per session" hint="Session pauses when reached">
          {(p) => <Input {...p} mono type="number" min={1} value={draft.max_model_turns_per_session} onChange={num("max_model_turns_per_session")} />}
        </Field>
        <Field label="Max tool calls per session">
          {(p) => <Input {...p} mono type="number" min={1} value={draft.max_tool_calls_per_session} onChange={num("max_tool_calls_per_session")} />}
        </Field>
        <Field label="Max tokens per session" hint="0 disables the token budget">
          {(p) => <Input {...p} mono type="number" min={0} value={draft.max_tokens_per_session} onChange={num("max_tokens_per_session")} />}
        </Field>
        <Field label="Consecutive text-only turns before pausing">
          {(p) => <Input {...p} mono type="number" min={1} max={10} value={draft.max_consecutive_text_turns} onChange={num("max_consecutive_text_turns")} />}
        </Field>
        <div className="col-span-2 mt-2 flex flex-col gap-2 border-t border-line pt-3">
          <Checkbox
            label="Allow fallback to another model on transient provider errors"
            checked={draft.allow_provider_fallback}
            onChange={(e) => setDraft({ ...draft, allow_provider_fallback: e.target.checked })}
          />
          <Callout tone="warn" title="Fallback is off by default.">
            When enabled, a rate-limited or unavailable provider is retried once with the selected configuration. Choose a configuration whose costs you accept; FixWithClicks never enables paid billing for you.
          </Callout>
          <Field label="Fallback configuration">
            {(p) => (
              <Select
                {...p}
                value={draft.fallback_model_configuration_id ?? ""}
                disabled={!draft.allow_provider_fallback}
                onChange={(e) => setDraft({ ...draft, fallback_model_configuration_id: e.target.value || null })}
              >
                <option value="">-</option>
                {(models.data ?? []).filter((m) => m.enabled).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.display_name} ({m.model_identifier})
                  </option>
                ))}
              </Select>
            )}
          </Field>
        </div>
        {error && <ErrorState className="col-span-2" title={error} />}
        <div className="col-span-2">
          <Button variant="primary" loading={save.isPending} onClick={() => save.mutate(draft)}>
            Save policy
          </Button>
        </div>
      </div>
    </Panel>
  );
}
