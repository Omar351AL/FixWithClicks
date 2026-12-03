import { useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";
import {
  Button,
  Callout,
  Dialog,
  ErrorState,
  Field,
  Input,
  SegmentedControl,
  Select,
  Textarea,
  toast,
} from "@/design-system";
import { api, errorMessage } from "@/services/api-client";
import { usePreferences } from "@/services/preferences";
import { useEnabledModels, useScenarios } from "@/services/queries";
import type { DiagnosticSession } from "@/types/api";

interface FormState {
  title: string;
  device_name: string;
  board_identifier: string;
  device_description: string;
  reported_symptoms: string;
  instrument_mode: "simulated" | "manual";
  simulator_scenario_id: string;
  model_configuration_id: string;
  instruction_language: "en" | "ar";
}

export function validateSessionForm(f: FormState): Partial<Record<keyof FormState, string>> {
  const errors: Partial<Record<keyof FormState, string>> = {};
  if (f.title.trim().length < 3) errors.title = "At least 3 characters";
  if (!f.device_name.trim()) errors.device_name = "Required";
  if (f.reported_symptoms.trim().length < 5) errors.reported_symptoms = "Describe the fault (at least 5 characters)";
  if (f.instrument_mode === "simulated" && !f.simulator_scenario_id) errors.simulator_scenario_id = "Choose a scenario";
  return errors;
}

export function NewSessionDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  return open ? <NewSessionDialogContent onClose={onClose} /> : null;
}

function NewSessionDialogContent({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const defaultLanguage = usePreferences((s) => s.defaultInstructionLanguage);
  const scenarios = useScenarios();
  const models = useEnabledModels();
  const initial = useMemo<FormState>(
    () => ({
      title: "",
      device_name: "",
      board_identifier: "",
      device_description: "",
      reported_symptoms: "",
      instrument_mode: "simulated",
      simulator_scenario_id: "",
      model_configuration_id: "",
      instruction_language: defaultLanguage,
    }),
    [defaultLanguage],
  );
  const [form, setForm] = useState<FormState>(() => initial);
  const [touched, setTouched] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const errors = validateSessionForm(form);
  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((f) => ({ ...f, [key]: value }));

  const chooseScenario = (id: string) => {
    const s = scenarios.data?.find((x) => x.scenario_id === id);
    setForm((f) => ({
      ...f,
      simulator_scenario_id: id,
      title: f.title || (s ? `Bench diagnosis: ${s.device_name}` : f.title),
      device_name: s?.device_name ?? f.device_name,
      board_identifier: s?.board_id ?? f.board_identifier,
      device_description: s?.bench_setup ?? f.device_description,
      reported_symptoms: s?.reported_symptoms ?? f.reported_symptoms,
    }));
  };

  const submit = async () => {
    setTouched(true);
    if (Object.keys(errors).length) return;
    setBusy(true);
    setError(null);
    try {
      const session = await api<DiagnosticSession>("/sessions", {
        method: "POST",
        body: {
          title: form.title.trim(),
          device_name: form.device_name.trim(),
          board_identifier: form.board_identifier.trim() || null,
          device_description: form.device_description.trim() || null,
          reported_symptoms: form.reported_symptoms.trim(),
          instrument_mode: form.instrument_mode,
          simulator_scenario_id: form.instrument_mode === "simulated" ? form.simulator_scenario_id : null,
          model_configuration_id: form.model_configuration_id || null,
          instruction_language: form.instruction_language,
        },
      });
      void qc.invalidateQueries({ queryKey: ["sessions"] });
      toast.ok(t("sessions.created"), session.title);
      onClose();
      navigate(`/sessions/${session.id}`);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const err = (k: keyof FormState) => (touched ? (errors[k] ?? null) : null);
  const noModels = models.data && models.data.length === 0;

  return (
    <Dialog
      open
      onClose={onClose}
      width="lg"
      title={t("sessions.createTitle")}
      description={t("sessions.createDescription")}
      footer={
        <>
          <Button onClick={onClose}>{t("common.cancel")}</Button>
          <Button variant="primary" loading={busy} disabled={!!noModels} onClick={() => void submit()}>
            {t("common.create")}
          </Button>
        </>
      }
    >
      <form
        className="grid grid-cols-2 gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        {noModels && <Callout tone="warn" className="col-span-2" title={t("sessions.noModels")} />}
        <div className="col-span-2 flex flex-wrap items-end gap-4">
          <div className="flex flex-col gap-1">
            <span className="text-xs font-medium text-text-2">{t("sessions.fieldInstrument")}</span>
            <SegmentedControl
              ariaLabel={t("sessions.fieldInstrument")}
              value={form.instrument_mode}
              onChange={(v) => set("instrument_mode", v)}
              options={[
                { value: "simulated", label: t("sessions.instrumentSimulated") },
                { value: "manual", label: t("sessions.instrumentManual") },
              ]}
            />
          </div>
          {form.instrument_mode === "simulated" && (
            <Field label={t("sessions.fieldScenario")} hint={t("sessions.scenarioHint")} error={err("simulator_scenario_id")} className="min-w-72 flex-1">
              {(p) => (
                <Select {...p} value={form.simulator_scenario_id} onChange={(e) => chooseScenario(e.target.value)}>
                  <option value="">-</option>
                  {(scenarios.data ?? []).map((s) => (
                    <option key={s.scenario_id} value={s.scenario_id}>
                      {s.scenario_id} - {s.title}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          )}
        </div>
        <Field label={t("sessions.fieldTitle")} required error={err("title")}>
          {(p) => <Input {...p} value={form.title} onChange={(e) => set("title", e.target.value)} />}
        </Field>
        <Field label={t("sessions.fieldDevice")} required error={err("device_name")}>
          {(p) => <Input {...p} value={form.device_name} onChange={(e) => set("device_name", e.target.value)} />}
        </Field>
        <Field label={t("sessions.fieldSymptoms")} required error={err("reported_symptoms")} className="col-span-2">
          {(p) => <Textarea {...p} rows={3} value={form.reported_symptoms} onChange={(e) => set("reported_symptoms", e.target.value)} />}
        </Field>
        <Field label={t("sessions.fieldDescription")} className="col-span-2">
          {(p) => <Textarea {...p} rows={2} value={form.device_description} onChange={(e) => set("device_description", e.target.value)} />}
        </Field>
        <Field label={t("sessions.fieldBoardId")}>
          {(p) => (
            <Input
              {...p}
              mono
              value={form.board_identifier}
              disabled={form.instrument_mode === "simulated"}
              onChange={(e) => set("board_identifier", e.target.value)}
            />
          )}
        </Field>
        <Field label={t("sessions.fieldModel")}>
          {(p) => (
            <Select {...p} value={form.model_configuration_id} onChange={(e) => set("model_configuration_id", e.target.value)}>
              <option value="">
                {models.data?.find((m) => m.is_default)?.display_name ?? "-"} {t("sessions.defaultSuffix")}
              </option>
              {(models.data ?? [])
                .filter((m) => !m.is_default)
                .map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.display_name} ({m.provider_display_name})
                  </option>
                ))}
            </Select>
          )}
        </Field>
        <Field label={t("sessions.fieldLanguage")}>
          {(p) => (
            <Select {...p} value={form.instruction_language} onChange={(e) => set("instruction_language", e.target.value as "en" | "ar")}>
              <option value="en">English</option>
              <option value="ar">العربية (Arabic)</option>
            </Select>
          )}
        </Field>
        {error && <ErrorState className="col-span-2" title={error} />}
        <button type="submit" hidden />
      </form>
    </Dialog>
  );
}
