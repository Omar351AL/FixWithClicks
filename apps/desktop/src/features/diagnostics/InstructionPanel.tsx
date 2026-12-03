/**
 * The technician's current instruction. Renders the pending request by kind with the
 * controls needed to answer it, or the session state when nothing is pending.
 * Ctrl+Enter triggers the primary action.
 */
import {
  CheckCircle2,
  CircleAlert,
  ClipboardCheck,
  Hand,
  HelpCircle,
  PauseCircle,
  Play,
  Plug,
  TriangleAlert,
  XCircle,
} from "lucide-react";
import type { ReactNode } from "react";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";
import { OutcomeBadge, ProbeChip, SourceTag } from "@/components/domain";
import {
  Button,
  Callout,
  Checkbox,
  ErrorState,
  Field,
  Input,
  SegmentedControl,
  Select,
  Spinner,
  Textarea,
  toast,
} from "@/design-system";
import { errorMessage } from "@/services/api-client";
import { useRespond, useSessionAction } from "@/services/queries";
import type { SessionDetail, TechnicianRequest } from "@/types/api";
import { humanize } from "@/utilities/format";

function useCtrlEnter(action: (() => void) | null) {
  const ref = useRef(action);
  useEffect(() => {
    ref.current = action;
  });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && ref.current) {
        e.preventDefault();
        ref.current();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
}

function Frame({
  icon,
  tone = "accent",
  eyebrow,
  title,
  children,
}: {
  icon: ReactNode;
  tone?: "accent" | "info" | "warn" | "danger" | "ok" | "neutral";
  eyebrow: ReactNode;
  title: ReactNode;
  children?: ReactNode;
}) {
  const tones = {
    accent: "text-accent bg-accent-soft",
    info: "text-info bg-info-soft",
    warn: "text-warn bg-warn-soft",
    danger: "text-danger bg-danger-soft",
    ok: "text-ok bg-ok-soft",
    neutral: "text-text-2 bg-hover",
  };
  return (
    <div className="flex gap-3">
      <div className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-md ${tones[tone]}`}>{icon}</div>
      <div className="min-w-0 flex-1">
        <div className="text-2xs font-semibold uppercase tracking-wider text-text-3">{eyebrow}</div>
        <h3 className="mt-0.5 text-[15px] font-semibold leading-snug text-text">{title}</h3>
        {children && <div className="mt-3 flex flex-col gap-3">{children}</div>}
      </div>
    </div>
  );
}

function DeclineControl({ onDecline, busy }: { onDecline: (note: string) => void; busy: boolean }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  if (!open)
    return (
      <Button variant="ghost" onClick={() => setOpen(true)}>
        {t("workspace.cannotPerform")}
      </Button>
    );
  return (
    <div className="flex w-full items-end gap-2">
      <Field label={t("workspace.declineReason")} className="flex-1">
        {(p) => <Input {...p} autoFocus value={note} onChange={(e) => setNote(e.target.value)} />}
      </Field>
      <Button disabled={!note.trim()} loading={busy} onClick={() => onDecline(note.trim())}>
        {t("workspace.submitDecline")}
      </Button>
    </div>
  );
}

function RequestBody({ request, sessionId }: { request: TechnicianRequest; sessionId: string }) {
  const { t } = useTranslation();
  const respond = useRespond(sessionId);
  const d = request.details;
  const [value, setValue] = useState("");
  const [unit, setUnit] = useState(d.accepted_units?.[0] ?? "");
  const [overload, setOverload] = useState(false);
  const [beep, setBeep] = useState(false);
  const [note, setNote] = useState("");
  const [text, setText] = useState("");
  const [result, setResult] = useState<"pass" | "partial" | "fail">("pass");

  const send = (body: Record<string, unknown>) =>
    respond.mutate(
      { requestId: request.id, body },
      { onError: (e) => toast.error("Response not accepted", errorMessage(e)) },
    );
  const decline = (reason: string) => send({ action: "decline", note: reason });
  const busy = respond.isPending;
  const numeric = value.trim() !== "" && Number.isFinite(Number(value));

  let primary: (() => void) | null = null;
  let content: ReactNode = null;

  switch (request.kind) {
    case "probe_placement":
    case "manual_measurement": {
      const manual = request.kind === "manual_measurement";
      primary = manual
        ? () => (overload || numeric) && send({ action: "submit", value: overload ? null : Number(value), unit, overload, continuity: d.function === "continuity" ? beep : null })
        : () => send({ action: "confirm" });
      content = (
        <Frame icon={<Hand size={16} />} eyebrow={d.function_label ?? "Measurement"} title={request.title}>
          <div className="grid grid-cols-2 gap-2">
            {d.positive && <ProbeChip color="red" label={t("workspace.red")} location={d.positive.description} />}
            {d.negative && <ProbeChip color="black" label={t("workspace.black")} location={d.negative.description} />}
          </div>
          {d.requires_de_energized && (
            <Callout tone="warn" icon={<Plug size={14} />} title={t("workspace.keepDeEnergised")} />
          )}
          {d.purpose && (
            <p className="text-xs text-text-2">
              <span className="font-medium text-text-3">{t("workspace.purpose")}: </span>
              {d.purpose}
            </p>
          )}
          {d.steps && (
            <ol className="list-decimal space-y-0.5 ps-5 text-[13px] text-text">
              {d.steps.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ol>
          )}
          {manual && (
            <div className="flex flex-wrap items-end gap-3 rounded-md border border-line bg-inset p-3">
              <Field label={t("workspace.reading")} className="w-40">
                {(p) => (
                  <Input {...p} mono autoFocus inputMode="decimal" disabled={overload} value={value} onChange={(e) => setValue(e.target.value)} />
                )}
              </Field>
              <Field label={t("workspace.unit")} className="w-28">
                {(p) => (
                  <Select {...p} value={unit} disabled={overload} onChange={(e) => setUnit(e.target.value)}>
                    {(d.accepted_units ?? []).map((u) => (
                      <option key={u} value={u}>
                        {u === "ohm" ? "Ohm" : u === "kohm" ? "kOhm" : u === "Mohm" ? "MOhm" : u}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
              <Checkbox label={t("workspace.overload")} checked={overload} onChange={(e) => setOverload(e.target.checked)} />
              {d.function === "continuity" && (
                <Checkbox label={t("workspace.continuityBeep")} checked={beep} onChange={(e) => setBeep(e.target.checked)} />
              )}
            </div>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="primary" loading={busy} disabled={manual && !overload && !numeric} onClick={() => primary?.()}>
              {manual ? t("workspace.submitReading") : t("workspace.probesInPlace")}
            </Button>
            <DeclineControl onDecline={decline} busy={busy} />
            {d.source_type && <SourceTag source={d.source_type} className="ms-auto" />}
          </div>
        </Frame>
      );
      break;
    }
    case "technician_action": {
      primary = () => send({ action: "confirm", note: note || undefined });
      content = (
        <Frame icon={<Plug size={16} />} tone="info" eyebrow={humanize(d.action_kind)} title={request.title}>
          <p className="text-[13px] text-text">{request.instruction}</p>
          {d.reason && <p className="text-xs text-text-2">{d.reason}</p>}
          {d.safety_note && <Callout tone="warn" icon={<TriangleAlert size={14} />} title={d.safety_note} />}
          <Field label={t("workspace.optionalNote")}>
            {(p) => <Input {...p} value={note} onChange={(e) => setNote(e.target.value)} />}
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" icon={<CheckCircle2 size={14} />} loading={busy} onClick={() => primary?.()}>
              {d.confirmation_label ?? "Done"}
            </Button>
            <DeclineControl onDecline={decline} busy={busy} />
          </div>
        </Frame>
      );
      break;
    }
    case "confirmation": {
      content = (
        <Frame icon={<HelpCircle size={16} />} tone="info" eyebrow="Question" title={request.instruction}>
          {d.reason && <p className="text-xs text-text-2">{d.reason}</p>}
          <Field label={t("workspace.optionalNote")}>
            {(p) => <Input {...p} value={note} onChange={(e) => setNote(e.target.value)} />}
          </Field>
          <div className="flex gap-2">
            <Button variant="primary" loading={busy} onClick={() => send({ action: "answer", answer: true, note: note || undefined })}>
              {t("workspace.answerYes")}
            </Button>
            <Button loading={busy} onClick={() => send({ action: "answer", answer: false, note: note || undefined })}>
              {t("workspace.answerNo")}
            </Button>
          </div>
        </Frame>
      );
      break;
    }
    case "text_input": {
      primary = () => text.trim() && send({ action: "submit", text: text.trim() });
      content = (
        <Frame icon={<HelpCircle size={16} />} tone="info" eyebrow="Information requested" title={request.title}>
          <p className="text-[13px] text-text">{request.instruction}</p>
          <Field label={d.input_label ?? "Answer"}>
            {(p) => <Textarea {...p} autoFocus rows={3} value={text} onChange={(e) => setText(e.target.value)} />}
          </Field>
          <div className="flex gap-2">
            <Button variant="primary" loading={busy} disabled={!text.trim()} onClick={() => primary?.()}>
              {t("workspace.submit")}
            </Button>
            <DeclineControl onDecline={decline} busy={busy} />
          </div>
        </Frame>
      );
      break;
    }
    case "verification": {
      primary = () => send({ action: "submit", result, note: note || undefined });
      content = (
        <Frame icon={<ClipboardCheck size={16} />} tone="ok" eyebrow="Verification" title={request.title}>
          <p className="text-[13px] text-text">{request.instruction}</p>
          <ul className="list-disc space-y-0.5 ps-5 text-[13px]">
            {(d.checks ?? []).map((c, i) => (
              <li key={i}>{c}</li>
            ))}
          </ul>
          <div className="flex flex-wrap items-end gap-3">
            <div className="flex flex-col gap-1">
              <span className="text-xs font-medium text-text-2">{t("workspace.verificationResult")}</span>
              <SegmentedControl
                ariaLabel={t("workspace.verificationResult")}
                value={result}
                onChange={setResult}
                options={[
                  { value: "pass", label: t("workspace.pass") },
                  { value: "partial", label: t("workspace.partial") },
                  { value: "fail", label: t("workspace.fail") },
                ]}
              />
            </div>
            <Field label={t("workspace.optionalNote")} className="flex-1">
              {(p) => <Input {...p} value={note} onChange={(e) => setNote(e.target.value)} />}
            </Field>
          </div>
          <div className="flex gap-2">
            <Button variant="primary" loading={busy} onClick={() => primary?.()}>
              {t("workspace.submit")}
            </Button>
            <DeclineControl onDecline={decline} busy={busy} />
          </div>
        </Frame>
      );
      break;
    }
    case "review_conclusion": {
      primary = () => send({ action: "accept" });
      content = (
        <Frame icon={<ClipboardCheck size={16} />} tone="ok" eyebrow={t("workspace.diagnosis")} title={request.title}>
          <div className="flex items-center gap-2 text-xs text-text-2">
            {t("workspace.proposedOutcome")}: <span className="font-medium capitalize text-text">{d.proposed_outcome}</span>
          </div>
          <p className="text-[13px] text-text">{request.instruction}</p>
          <Field label={t("workspace.continueNote")}>
            {(p) => <Textarea {...p} rows={2} value={note} onChange={(e) => setNote(e.target.value)} />}
          </Field>
          <div className="flex gap-2">
            <Button variant="primary" icon={<CheckCircle2 size={14} />} loading={busy} onClick={() => primary?.()}>
              {t("workspace.acceptConclusion")}
            </Button>
            <Button loading={busy} disabled={!note.trim()} onClick={() => send({ action: "continue", note: note.trim() })}>
              {t("workspace.continueInvestigation")}
            </Button>
          </div>
        </Frame>
      );
      break;
    }
  }
  useCtrlEnter(busy ? null : primary);
  return (
    <>
      {content}
      {primary && <p className="mt-3 text-2xs text-text-3">{t("workspace.shortcutHint")}</p>}
    </>
  );
}

export function InstructionPanel({ detail }: { detail: SessionDetail }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const s = detail.session;
  const action = useSessionAction(s.id);
  const run = (a: "start" | "resume") =>
    action.mutate(a, { onError: (e) => toast.error(`Could not ${a} the session`, errorMessage(e)) });

  if (detail.pending_request && !["PAUSED", "FAILED", "CANCELLED"].includes(s.status)) {
    return <RequestBody key={detail.pending_request.id} request={detail.pending_request} sessionId={s.id} />;
  }
  switch (s.status) {
    case "CREATED":
      return (
        <Frame icon={<Play size={16} />} eyebrow={t("status.CREATED")} title={t("workspace.readyToStart")}>
          <p className="text-[13px] text-text-2">{t("workspace.readyToStartBody")}</p>
          <div>
            <Button variant="primary" icon={<Play size={14} />} loading={action.isPending} onClick={() => run("start")}>
              {t("workspace.start")}
            </Button>
          </div>
        </Frame>
      );
    case "ANALYZING":
    case "EXECUTING_TOOL":
      return (
        <Frame icon={<Spinner size={16} />} eyebrow={t(`status.${s.status}`)} title={s.status === "ANALYZING" ? t("workspace.analyzing") : t("workspace.executing")}>
          <p className="text-[13px] text-text-2">{t("workspace.analyzingBody")}</p>
        </Frame>
      );
    case "PAUSED":
      return (
        <Frame icon={<PauseCircle size={16} />} tone="warn" eyebrow={t("status.PAUSED")} title={t("workspace.paused")}>
          {s.status_reason && <p className="text-[13px] text-text-2">{s.status_reason}</p>}
          <div>
            <Button variant="primary" loading={action.isPending} onClick={() => run("resume")}>
              {t("workspace.resume")}
            </Button>
          </div>
        </Frame>
      );
    case "FAILED":
      return (
        <Frame icon={<CircleAlert size={16} />} tone="danger" eyebrow={t("status.FAILED")} title={t("workspace.failed")}>
          <ErrorState title={s.status_reason ?? "The session failed"} message={s.last_error ?? undefined} />
          <div>
            <Button variant="primary" loading={action.isPending} onClick={() => run("resume")}>
              {t("workspace.resume")}
            </Button>
          </div>
        </Frame>
      );
    default:
      return (
        <Frame
          icon={s.status === "CANCELLED" ? <XCircle size={16} /> : <CheckCircle2 size={16} />}
          tone={s.status === "COMPLETED" ? "ok" : "neutral"}
          eyebrow={t(`status.${s.status}`)}
          title={detail.diagnosis?.summary ?? t("workspace.closed")}
        >
          <div className="flex items-center gap-2">
            <OutcomeBadge outcome={detail.diagnosis?.outcome ?? null} />
            {detail.latest_report_version && (
              <Button size="sm" onClick={() => navigate(`/reports/${s.id}`)}>
                {t("workspace.viewReport")}
              </Button>
            )}
          </div>
        </Frame>
      );
  }
}
