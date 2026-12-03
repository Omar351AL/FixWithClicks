import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Download, RefreshCw, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router";
import { OutcomeBadge, SourceTag } from "@/components/domain";
import {
  Badge,
  Button,
  Callout,
  DataTable,
  ErrorState,
  KeyValueList,
  LoadingState,
  PageHeader,
  Panel,
  toast,
} from "@/design-system";
import { BasisBadge } from "@/features/diagnostics/FindingsPanels";
import { ReadingValue } from "@/features/diagnostics/MeasurementTable";
import { api, errorMessage } from "@/services/api-client";
import { saveTextFile } from "@/services/file-export";
import { qk, useReport } from "@/services/queries";
import type { Measurement, ReportContent } from "@/types/api";
import { formatDateTime, functionLabel, humanize } from "@/utilities/format";

function Section({ title, children, badge }: { title: string; children: ReactNode; badge?: ReactNode }) {
  return (
    <Panel title={title} actions={badge}>
      {children}
    </Panel>
  );
}

function ReportBody({ c }: { c: ReportContent }) {
  const { t } = useTranslation();
  const dx = c.diagnosis;
  return (
    <div className="flex flex-col gap-3">
      {c.instruments.contains_simulated_data && (
        <Callout tone="warn" icon={<TriangleAlert size={14} />} title={t("reports.simulatedNotice")}>
          {c.disclaimers[0]}
        </Callout>
      )}
      <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
        <Section title="Session">
          <KeyValueList
            items={[
              ["Status", humanize(c.session.status)],
              ["Technician", c.session.technician],
              ["Started", formatDateTime(c.session.started_at)],
              ["Completed", formatDateTime(c.session.completed_at)],
              ["Model turns / tool calls", <span className="font-mono">{c.session.model_turns} / {c.session.tool_calls}</span>],
            ]}
          />
        </Section>
        <Section title="Device and AI model">
          <KeyValueList
            items={[
              ["Device", c.device.name],
              ["Board", <span className="font-mono">{c.device.board_identifier ?? "-"}</span>],
              ["Reported fault", c.reported_fault],
              ["AI model", `${c.ai_model.display_name ?? "-"} (${c.ai_model.provider ?? "-"})`],
              ["Model ID / prompt", <span className="font-mono text-xs">{c.ai_model.model_identifier} / {c.ai_model.prompt_version}</span>],
              ["Instrument", <span className="font-mono text-xs">{c.instruments.instrument_id}</span>],
            ]}
          />
        </Section>
      </div>
      {dx && (
        <Section
          title="Diagnosis"
          badge={
            <>
              <Badge tone="accent" mono>{t("common.modelGenerated")}</Badge>
              <OutcomeBadge outcome={dx.outcome} />
            </>
          }
        >
          <p className="text-[13px]">{dx.summary}</p>
          <KeyValueList
            className="mt-3"
            items={[
              ["Root cause", dx.root_cause],
              ["Confidence", dx.confidence],
              ["Faulty components", dx.faulty_components.map((f) => `${f.designator}: ${f.failure_mode} (${f.status})`).join("; ") || "None"],
            ]}
          />
          <ul className="mt-3 flex flex-col gap-1.5">
            {dx.evidence.map((e, i) => (
              <li key={i} className="flex items-start gap-2 text-xs">
                <BasisBadge basis={e.basis} />
                {e.statement}
              </li>
            ))}
          </ul>
          {dx.alternative_explanations.length > 0 && (
            <p className="mt-3 text-xs text-text-2"><span className="font-medium text-text">Alternatives: </span>{dx.alternative_explanations.join("; ")}</p>
          )}
          {dx.remaining_uncertainties.length > 0 && (
            <p className="mt-1 text-xs text-text-2"><span className="font-medium text-text">Uncertainties: </span>{dx.remaining_uncertainties.join("; ")}</p>
          )}
        </Section>
      )}
      <Panel title="Measurements" flush>
        <DataTable
          rows={c.measurements}
          rowKey={(m: Measurement) => m.id}
          columns={[
            { key: "n", header: "#", cell: (m: Measurement) => <span className="font-mono text-xs">{m.sequence}</span> },
            { key: "f", header: "Function", cell: (m: Measurement) => <span className="text-xs">{functionLabel(m.measurement_type)}</span> },
            { key: "p", header: "Probes", cell: (m: Measurement) => <span className="font-mono text-xs">{m.positive_probe.ref} / {m.negative_probe.ref}</span> },
            { key: "r", header: "Reading", numeric: true, cell: (m: Measurement) => <ReadingValue m={m} /> },
            { key: "s", header: "Source", cell: (m: Measurement) => <SourceTag source={m.source_type} /> },
          ]}
        />
      </Panel>
      <Section title="Procedures performed">
        <ol className="list-decimal space-y-0.5 ps-5 text-xs">
          {c.procedures.map((p, i) => (
            <li key={i}>
              <span className="font-mono text-text-2">{p.tool}</span> - {p.summary}{" "}
              <span className="text-text-3">({p.status})</span>
            </li>
          ))}
        </ol>
      </Section>
      {c.repair_recommendations.length > 0 && (
        <Section title="Repair recommendations" badge={<Badge tone="accent" mono>{t("common.modelGenerated")}</Badge>}>
          {c.repair_recommendations.map((r, i) => (
            <div key={i}>
              <ul className="list-disc ps-5 text-xs">
                {r.actions.map((a, j) => (
                  <li key={j}>
                    [{a.priority}] {a.action} {a.component && <span className="font-mono">({a.component})</span>}
                  </li>
                ))}
              </ul>
              {r.verification_steps.length > 0 && (
                <p className="mt-2 text-xs text-text-2"><span className="font-medium text-text">Verification: </span>{r.verification_steps.join("; ")}</p>
              )}
            </div>
          ))}
        </Section>
      )}
      <Section title="Disclaimers">
        <ul className="list-disc ps-5 text-xs text-text-2">
          {c.disclaimers.map((d, i) => (
            <li key={i}>{d}</li>
          ))}
        </ul>
        <p className="mt-2 font-mono text-2xs text-text-3">{c.generator} - format {c.format_version}</p>
      </Section>
    </div>
  );
}

export function ReportPage() {
  const { t } = useTranslation();
  const { sessionId = "" } = useParams();
  const qc = useQueryClient();
  const report = useReport(sessionId);
  const regenerate = useMutation({
    mutationFn: () => api(`/sessions/${sessionId}/report`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: qk.report(sessionId) }),
    onError: (e) => toast.error("Report generation failed", errorMessage(e)),
  });
  const exportAs = async (format: "markdown" | "json") => {
    try {
      const content =
        format === "json"
          ? JSON.stringify(await api(`/sessions/${sessionId}/report/export?format=json`), null, 2)
          : await api<string>(`/sessions/${sessionId}/report/export?format=markdown`, { raw: true });
      const name = `fixwithclicks-report-${sessionId.slice(0, 8)}.${format === "json" ? "json" : "md"}`;
      if (await saveTextFile(name, content, format === "json" ? "application/json" : "text/markdown")) {
        toast.ok(t("reports.exported"), name);
      }
    } catch (e) {
      toast.error("Export failed", errorMessage(e));
    }
  };
  return (
    <div className="p-5">
      <PageHeader
        title={
          <span className="flex items-center gap-2">
            <Link to={`/sessions/${sessionId}`} aria-label="Back to session" className="text-text-3 hover:text-text">
              <ArrowLeft size={16} />
            </Link>
            {report.data?.content.session.title ?? t("reports.title")}
          </span>
        }
        description={report.data ? `Report v${report.data.version} - ${formatDateTime(report.data.generated_at)}` : undefined}
        actions={
          report.data && (
            <>
              <Button icon={<RefreshCw size={14} />} loading={regenerate.isPending} onClick={() => regenerate.mutate()}>
                {t("reports.generate")}
              </Button>
              <Button icon={<Download size={14} />} onClick={() => void exportAs("json")}>
                {t("reports.exportJson")}
              </Button>
              <Button variant="primary" icon={<Download size={14} />} onClick={() => void exportAs("markdown")}>
                {t("reports.exportMarkdown")}
              </Button>
            </>
          )
        }
      />
      {report.isLoading && <LoadingState />}
      {report.isError && <ErrorState title={errorMessage(report.error)} />}
      {report.data && <ReportBody c={report.data.content} />}
    </div>
  );
}
