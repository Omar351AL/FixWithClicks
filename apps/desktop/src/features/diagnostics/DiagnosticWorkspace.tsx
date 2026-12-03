import { ArrowLeft, Ban, FileText, Pause, Play, Send, Waves } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router";
import { PowerIndicator, SessionStatusBadge, SourceTag } from "@/components/domain";
import {
  Badge,
  Button,
  Dialog,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  Panel,
  toast,
} from "@/design-system";
import { useSessionLiveEvents } from "@/hooks/useSessionLiveEvents";
import { errorMessage } from "@/services/api-client";
import {
  useAddNote,
  useInstruments,
  useMeasurements,
  useSessionAction,
  useSessionDetail,
  useSessionEventsList,
} from "@/services/queries";
import type { Measurement } from "@/types/api";
import { functionLabel, humanize, splitReading } from "@/utilities/format";
import { DiagnosisPanel, HypothesesList, ObservationsList } from "./FindingsPanels";
import { InstructionPanel } from "./InstructionPanel";
import { MeasurementTable } from "./MeasurementTable";
import { Timeline } from "./Timeline";

function LastReading({ m }: { m: Measurement | undefined }) {
  if (!m) return null;
  const { value, unit } = splitReading(m.display_value);
  return (
    <div className="flex items-center gap-4 rounded-md border border-line bg-inset px-4 py-2.5">
      <div className="min-w-0">
        <div className="text-2xs font-semibold uppercase tracking-wide text-text-3">Last reading - {functionLabel(m.measurement_type)}</div>
        <div className="font-mono text-xs text-text-2">
          <span className="text-probe-red">{m.positive_probe.ref}</span> / {m.negative_probe.ref}
        </div>
      </div>
      <div className="ms-auto flex items-baseline gap-1.5 font-mono tabular">
        <span className={m.overload ? "text-2xl text-warn" : "text-2xl text-text"}>{value}</span>
        <span className="text-sm text-text-2">{unit}</span>
      </div>
      <SourceTag source={m.source_type} />
    </div>
  );
}

function NotesBox({ sessionId, disabled }: { sessionId: string; disabled: boolean }) {
  const { t } = useTranslation();
  const [text, setText] = useState("");
  const add = useAddNote(sessionId);
  return (
    <form
      className="flex gap-2 border-t border-line p-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (!text.trim()) return;
        add.mutate(text.trim(), {
          onSuccess: () => setText(""),
          onError: (err) => toast.error("Note not sent", errorMessage(err)),
        });
      }}
    >
      <Input
        aria-label={t("workspace.notes")}
        placeholder={t("workspace.notePlaceholder")}
        value={text}
        disabled={disabled}
        onChange={(e) => setText(e.target.value)}
      />
      <Button type="submit" size="md" icon={<Send size={13} />} disabled={disabled || !text.trim()} loading={add.isPending}>
        {t("workspace.send")}
      </Button>
    </form>
  );
}

export function DiagnosticWorkspace() {
  const { t } = useTranslation();
  const { sessionId = "" } = useParams();
  const navigate = useNavigate();
  const { connected } = useSessionLiveEvents(sessionId);
  const detail = useSessionDetail(sessionId, connected ? false : 3000);
  const events = useSessionEventsList(sessionId);
  const measurements = useMeasurements(sessionId);
  const instruments = useInstruments();
  const action = useSessionAction(sessionId);
  const [confirmCancel, setConfirmCancel] = useState(false);

  if (detail.isLoading) return <LoadingState />;
  if (detail.isError || !detail.data)
    return (
      <div className="p-5">
        <ErrorState title={errorMessage(detail.error)} onRetry={() => void detail.refetch()} />
      </div>
    );

  const d = detail.data;
  const s = d.session;
  const run = (a: "start" | "pause" | "resume" | "cancel" | "archive") =>
    action.mutate(a, { onError: (e) => toast.error(`Could not ${a} the session`, errorMessage(e)) });
  const canPause = !s.is_terminal && !["CREATED", "PAUSED", "FAILED"].includes(s.status);
  const canResume = s.status === "PAUSED" || s.status === "FAILED";
  const instrument = instruments.data?.find((i) => i.instrument_id === s.instrument_id);
  const allMeasurements = measurements.data ?? [];

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* Session header */}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line bg-surface px-4 py-2.5">
        <Link to="/sessions" className="text-text-3 hover:text-text" aria-label="Back to sessions">
          <ArrowLeft size={16} />
        </Link>
        <div className="min-w-0">
          <h1 className="truncate text-[15px] font-semibold">{s.title}</h1>
          <div className="flex items-center gap-2 text-xs text-text-3">
            <span className="truncate">{s.device_name}</span>
            {s.board_identifier && <span className="font-mono">{s.board_identifier}</span>}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <SessionStatusBadge status={s.status} />
          <Badge>{t("workspace.stage")}: {humanize(s.stage)}</Badge>
          <PowerIndicator state={s.power_state} />
          <SourceTag source={s.is_simulated ? "simulated" : "manual_entry"} />
          <Badge tone={connected ? "ok" : "neutral"} dot>
            {connected ? t("connection.live") : t("connection.polling")}
          </Badge>
        </div>
        <div className="ms-auto flex items-center gap-2">
          <span className="me-2 hidden text-xs text-text-3 2xl:inline">
            {s.model_display_name} <span className="font-mono">({s.model_identifier})</span> - {t("workspace.turns")}{" "}
            <span className="font-mono tabular">{s.model_turns}</span>
          </span>
          {s.status === "CREATED" && (
            <Button variant="primary" icon={<Play size={14} />} loading={action.isPending} onClick={() => run("start")}>
              {t("workspace.start")}
            </Button>
          )}
          {canPause && (
            <Button icon={<Pause size={14} />} onClick={() => run("pause")}>
              {t("workspace.pause")}
            </Button>
          )}
          {canResume && (
            <Button variant="primary" icon={<Play size={14} />} onClick={() => run("resume")}>
              {t("workspace.resume")}
            </Button>
          )}
          {!s.is_terminal && (
            <Button variant="danger" icon={<Ban size={14} />} onClick={() => setConfirmCancel(true)}>
              {t("workspace.cancel")}
            </Button>
          )}
          {d.latest_report_version && (
            <Button icon={<FileText size={14} />} onClick={() => navigate(`/reports/${s.id}`)}>
              {t("workspace.report")}
            </Button>
          )}
        </div>
      </div>

      {/* Workspace grid */}
      <div className="grid min-h-0 flex-1 grid-cols-[280px_minmax(0,1fr)_320px] gap-3 overflow-hidden p-3 max-xl:grid-cols-[minmax(0,1fr)_300px]">
        <div className="flex min-h-0 flex-col gap-3 overflow-y-auto max-xl:hidden [&>*]:shrink-0">
          <Panel title={t("workspace.case")}>
            <div className="text-2xs font-semibold uppercase tracking-wide text-text-3">{t("workspace.symptoms")}</div>
            <p className="mt-1 text-[13px] text-text">{s.reported_symptoms}</p>
            {s.device_description && (
              <>
                <div className="mt-3 text-2xs font-semibold uppercase tracking-wide text-text-3">{t("workspace.device")}</div>
                <p className="mt-1 text-xs text-text-2">{s.device_description}</p>
              </>
            )}
            {s.board_state.isolated_pins && s.board_state.isolated_pins.length > 0 && (
              <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
                <span className="text-text-3">Isolated pins:</span>
                {s.board_state.isolated_pins.map((p) => (
                  <Badge key={p} tone="warn" mono>
                    {p}
                  </Badge>
                ))}
              </div>
            )}
          </Panel>
          <Panel title={t("workspace.hypotheses")}>
            <HypothesesList hypotheses={d.hypotheses} />
          </Panel>
          {d.observations.length > 0 && (
            <Panel title={t("workspace.observations")}>
              <ObservationsList observations={d.observations} />
            </Panel>
          )}
        </div>

        <div className="flex min-h-0 flex-col gap-3 overflow-y-auto [&>*]:shrink-0">
          <Panel title={t("workspace.instruction")} className="border-line-strong" bodyClassName="p-4">
            <InstructionPanel detail={d} />
          </Panel>
          <LastReading m={allMeasurements[allMeasurements.length - 1]} />
          {d.diagnosis && <DiagnosisPanel diagnosis={d.diagnosis} repairs={d.repairs} />}
          <Panel
            title={t("workspace.measurements")}
            flush
            actions={<span className="font-mono text-2xs text-text-3">{allMeasurements.length}</span>}
          >
            <MeasurementTable measurements={allMeasurements} />
          </Panel>
          <Panel title={t("workspace.waveform")}>
            {instrument?.waveform_capture ? null : (
              <EmptyState icon={<Waves size={20} strokeWidth={1.5} />} title={t("workspace.waveformUnavailable")} className="py-3" />
            )}
          </Panel>
        </div>

        <div className="flex min-h-0 flex-col">
          <Panel title={t("workspace.timeline")} flush className="min-h-0 flex-1" bodyClassName="flex min-h-0 flex-col">
            <div className="min-h-0 flex-1">
              <Timeline events={events.data ?? []} />
            </div>
            <NotesBox sessionId={s.id} disabled={s.is_terminal || s.status === "CREATED"} />
          </Panel>
        </div>
      </div>

      <Dialog
        open={confirmCancel}
        onClose={() => setConfirmCancel(false)}
        width="sm"
        title={t("workspace.cancel")}
        footer={
          <>
            <Button onClick={() => setConfirmCancel(false)}>{t("common.close")}</Button>
            <Button
              variant="danger"
              onClick={() => {
                setConfirmCancel(false);
                run("cancel");
              }}
            >
              {t("workspace.cancel")}
            </Button>
          </>
        }
      >
        <p className="text-[13px] text-text-2">{t("workspace.cancelConfirm")}</p>
      </Dialog>
    </div>
  );
}
