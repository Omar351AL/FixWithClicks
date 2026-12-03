import { FileText } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";
import { OutcomeBadge, SessionStatusBadge, SourceTag } from "@/components/domain";
import { DataTable, EmptyState, ErrorState, LoadingState, PageHeader, Panel } from "@/design-system";
import { errorMessage } from "@/services/api-client";
import { useReports } from "@/services/queries";
import type { ReportSummary } from "@/types/api";
import { formatDateTime } from "@/utilities/format";

export function ReportsPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const reports = useReports();
  return (
    <div className="flex h-full flex-col p-5">
      <PageHeader title={t("reports.title")} description={t("reports.description")} />
      <Panel flush className="min-h-0 flex-1" bodyClassName="overflow-auto">
        {reports.isLoading ? (
          <LoadingState />
        ) : reports.isError ? (
          <div className="p-3">
            <ErrorState title={errorMessage(reports.error)} onRetry={() => void reports.refetch()} />
          </div>
        ) : (
          <DataTable
            caption={t("reports.title")}
            rows={reports.data ?? []}
            rowKey={(r) => r.report_id}
            onRowClick={(r) => navigate(`/reports/${r.session_id}`)}
            empty={<EmptyState icon={<FileText size={22} strokeWidth={1.5} />} title={t("reports.empty")} description={t("reports.emptyBody")} />}
            columns={[
              {
                key: "title",
                header: t("sessions.colTitle"),
                cell: (r: ReportSummary) => (
                  <div className="min-w-0 py-1">
                    <div className="truncate font-medium">{r.title}</div>
                    <div className="truncate text-xs text-text-3">{r.summary ?? r.device_name}</div>
                  </div>
                ),
              },
              { key: "status", header: t("sessions.colStatus"), cell: (r: ReportSummary) => <SessionStatusBadge status={r.status} /> },
              { key: "outcome", header: "Outcome", cell: (r: ReportSummary) => <OutcomeBadge outcome={r.outcome} /> },
              {
                key: "data",
                header: "Data",
                cell: (r: ReportSummary) => (r.contains_simulated_data ? <SourceTag source="simulated" /> : null),
              },
              { key: "version", header: "Ver.", numeric: true, cell: (r: ReportSummary) => <span className="font-mono text-xs">v{r.version}</span> },
              { key: "date", header: "Generated", cell: (r: ReportSummary) => <span className="text-xs text-text-2">{formatDateTime(r.generated_at)}</span> },
            ]}
          />
        )}
      </Panel>
    </div>
  );
}
