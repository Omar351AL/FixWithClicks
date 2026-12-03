import { useTranslation } from "react-i18next";
import { OutcomeBadge } from "@/components/domain";
import { Badge, EmptyState, KeyValueList, Panel, type Tone } from "@/design-system";
import type { Diagnosis, Hypothesis, Observation, Repair } from "@/types/api";

const HYP_TONE: Record<Hypothesis["status"], Tone> = {
  proposed: "neutral",
  supported: "info",
  weakened: "warn",
  refuted: "neutral",
  confirmed: "ok",
};

const BASIS_LABEL = { observed: "Observed", confirmed_fact: "Confirmed fact", interpretation: "Interpretation" } as const;
const BASIS_TONE: Record<keyof typeof BASIS_LABEL, Tone> = { observed: "info", confirmed_fact: "ok", interpretation: "accent" };

export function BasisBadge({ basis }: { basis: keyof typeof BASIS_LABEL }) {
  return <Badge tone={BASIS_TONE[basis]}>{BASIS_LABEL[basis]}</Badge>;
}

export function HypothesesList({ hypotheses }: { hypotheses: Hypothesis[] }) {
  const { t } = useTranslation();
  if (!hypotheses.length) return <EmptyState title={t("workspace.noHypotheses")} className="py-4" />;
  return (
    <ul className="flex flex-col gap-2">
      {hypotheses.map((h) => (
        <li key={h.key} className="rounded-md border border-line bg-inset p-2.5">
          <div className="flex items-center gap-2">
            <span className="font-mono text-2xs text-text-3">{h.key}</span>
            <span className={h.status === "refuted" ? "flex-1 text-xs text-text-3 line-through" : "flex-1 text-xs font-medium"}>{h.title}</span>
            <Badge tone={HYP_TONE[h.status]}>{h.status}</Badge>
          </div>
          {h.rationale && <p className="mt-1 text-xs text-text-2">{h.rationale}</p>}
          <div className="mt-1 text-2xs text-text-3">Likelihood: {h.likelihood}</div>
        </li>
      ))}
    </ul>
  );
}

export function ObservationsList({ observations }: { observations: Observation[] }) {
  if (!observations.length) return null;
  return (
    <ul className="flex flex-col gap-1.5">
      {observations.map((o) => (
        <li key={o.id} className="flex items-start gap-2 text-xs">
          <BasisBadge basis={o.basis} />
          <span className="text-text">{o.statement}</span>
        </li>
      ))}
    </ul>
  );
}

export function DiagnosisPanel({ diagnosis, repairs }: { diagnosis: Diagnosis; repairs: Repair[] }) {
  const { t } = useTranslation();
  return (
    <Panel
      title={t("workspace.diagnosis")}
      actions={
        <>
          <Badge tone="accent" mono>
            {t("common.modelGenerated")}
          </Badge>
          <OutcomeBadge outcome={diagnosis.outcome} />
        </>
      }
    >
      <p className="text-[13px] text-text">{diagnosis.summary}</p>
      <KeyValueList
        className="mt-3"
        items={[
          [t("workspace.rootCause"), diagnosis.root_cause],
          [t("workspace.confidence"), <span className="capitalize">{diagnosis.confidence}</span>],
          [
            "Components",
            diagnosis.faulty_components.length ? (
              <div className="flex flex-wrap gap-1.5">
                {diagnosis.faulty_components.map((c) => (
                  <Badge key={c.designator} tone={c.status === "confirmed" ? "danger" : "warn"} title={c.failure_mode}>
                    <span className="font-mono">{c.designator}</span> {c.failure_mode} ({c.status})
                  </Badge>
                ))}
              </div>
            ) : (
              t("common.none")
            ),
          ],
        ]}
      />
      <h4 className="mt-4 text-2xs font-semibold uppercase tracking-wide text-text-3">{t("workspace.evidence")}</h4>
      <ul className="mt-1.5 flex flex-col gap-1.5">
        {diagnosis.supporting_evidence.map((e, i) => (
          <li key={i} className="flex items-start gap-2 text-xs">
            <BasisBadge basis={e.basis} />
            <span>{e.statement}</span>
          </li>
        ))}
      </ul>
      {diagnosis.alternative_explanations.length > 0 && (
        <>
          <h4 className="mt-4 text-2xs font-semibold uppercase tracking-wide text-text-3">{t("workspace.alternatives")}</h4>
          <ul className="mt-1 list-disc ps-5 text-xs text-text-2">
            {diagnosis.alternative_explanations.map((a, i) => (
              <li key={i}>{a}</li>
            ))}
          </ul>
        </>
      )}
      {diagnosis.remaining_uncertainties.length > 0 && (
        <>
          <h4 className="mt-4 text-2xs font-semibold uppercase tracking-wide text-text-3">{t("workspace.uncertainties")}</h4>
          <ul className="mt-1 list-disc ps-5 text-xs text-text-2">
            {diagnosis.remaining_uncertainties.map((a, i) => (
              <li key={i}>{a}</li>
            ))}
          </ul>
        </>
      )}
      {repairs.length > 0 && (
        <>
          <h4 className="mt-4 text-2xs font-semibold uppercase tracking-wide text-text-3">{t("workspace.repairs")}</h4>
          {repairs.map((r) => (
            <div key={r.id} className="mt-1.5">
              <ul className="flex flex-col gap-1">
                {r.actions.map((a, i) => (
                  <li key={i} className="flex items-start gap-2 text-xs">
                    <Badge tone={a.priority === "required" ? "danger" : a.priority === "recommended" ? "warn" : "neutral"}>{a.priority}</Badge>
                    <span>
                      {a.action}
                      {a.component && <span className="ms-1 font-mono text-text-3">[{a.component}]</span>}
                    </span>
                  </li>
                ))}
              </ul>
              {r.verification_steps.length > 0 && (
                <>
                  <div className="mt-2 text-2xs font-semibold uppercase tracking-wide text-text-3">{t("workspace.verificationSteps")}</div>
                  <ul className="mt-1 list-disc ps-5 text-xs text-text-2">
                    {r.verification_steps.map((v, i) => (
                      <li key={i}>{v}</li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          ))}
        </>
      )}
    </Panel>
  );
}
