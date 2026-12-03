/** Domain-specific presentation components shared across features. */
import { useTranslation } from "react-i18next";
import { Badge, cx, type Tone } from "@/design-system";
import type { PowerState, SessionStatus, SourceType } from "@/types/api";

const STATUS_TONES: Record<SessionStatus, Tone> = {
  CREATED: "neutral",
  ANALYZING: "accent",
  EXECUTING_TOOL: "accent",
  WAITING_FOR_TECHNICIAN: "info",
  WAITING_FOR_MEASUREMENT: "info",
  REVIEWING_RESULTS: "info",
  PAUSED: "warn",
  COMPLETED: "ok",
  INCONCLUSIVE: "neutral",
  FAILED: "danger",
  CANCELLED: "neutral",
};

const ACTIVE: SessionStatus[] = ["ANALYZING", "EXECUTING_TOOL"];

export function SessionStatusBadge({ status }: { status: SessionStatus }) {
  const { t } = useTranslation();
  return (
    <Badge tone={STATUS_TONES[status]} dot pulse={ACTIVE.includes(status)}>
      {t(`status.${status}`)}
    </Badge>
  );
}

export function SourceTag({ source, className }: { source: SourceType; className?: string }) {
  const { t } = useTranslation();
  const map: Record<SourceType, { tone: Tone; label: string }> = {
    simulated: { tone: "warn", label: t("common.simulated") },
    manual_entry: { tone: "info", label: t("common.manualEntry") },
    real_instrument: { tone: "ok", label: t("common.realInstrument") },
    imported: { tone: "neutral", label: t("common.imported") },
  };
  const entry = map[source];
  return (
    <Badge tone={entry.tone} mono className={className} title={`Data source: ${entry.label}`}>
      {entry.label}
    </Badge>
  );
}

export function PowerIndicator({ state }: { state: PowerState }) {
  const { t } = useTranslation();
  const tone: Record<PowerState, string> = {
    unknown: "text-text-3 border-line-strong",
    energized: "text-warn border-warn/50",
    de_energized: "text-ok border-ok/50",
  };
  return (
    <span
      className={cx("inline-flex h-6 items-center gap-1.5 rounded-sm border px-2 font-mono text-2xs uppercase", tone[state])}
      title="Power state as confirmed by the technician"
    >
      <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden>
        <path d="M5.5 0.5 1.5 5.5h3l-1 4 4-5h-3z" fill="currentColor" />
      </svg>
      {t(`power.${state}`)}
    </span>
  );
}

export function ProbeChip({ color, label, location }: { color: "red" | "black"; label: string; location: string }) {
  return (
    <div className="flex items-center gap-3 rounded-md border border-line-strong bg-inset px-3 py-2">
      <span
        aria-hidden
        className={cx(
          "h-3.5 w-3.5 shrink-0 rounded-full ring-2 ring-offset-2 ring-offset-inset",
          color === "red" ? "bg-probe-red ring-probe-red/40" : "bg-probe-black ring-probe-black/40",
        )}
      />
      <div className="min-w-0">
        <div className="text-2xs font-semibold uppercase tracking-wide text-text-3">{label}</div>
        <div className="truncate font-mono text-[15px] text-text">{location}</div>
      </div>
    </div>
  );
}

export function OutcomeBadge({ outcome }: { outcome: string | null }) {
  const { t } = useTranslation();
  if (!outcome) return null;
  const tone: Tone =
    outcome === "fault_confirmed" ? "danger" : outcome === "fault_suspected" ? "warn" : "neutral";
  return <Badge tone={tone}>{t(`outcome.${outcome}`, { defaultValue: outcome })}</Badge>;
}

export function BrandMark({ compact }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2">
      <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden>
        <rect x="1" y="1" width="22" height="22" rx="5" fill="var(--accent-soft)" stroke="var(--accent)" />
        <path d="M5 13h3l2-5 3 9 2-6 1.5 2H19" fill="none" stroke="var(--accent)" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {!compact && (
        <div className="leading-tight">
          <div className="text-[13px] font-semibold tracking-tight text-text">FixWithClicks</div>
          <div className="text-2xs text-text-3">You probe. AI diagnoses.</div>
        </div>
      )}
    </div>
  );
}
