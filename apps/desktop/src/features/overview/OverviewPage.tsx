import { Plus } from "lucide-react";
import type { ReactNode } from "react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";
import { OutcomeBadge, SessionStatusBadge, SourceTag } from "@/components/domain";
import {
  Badge,
  Button,
  DataTable,
  EmptyState,
  ErrorState,
  KeyValueList,
  LoadingState,
  PageHeader,
  Panel,
} from "@/design-system";
import { NewSessionDialog } from "@/features/sessions/NewSessionDialog";
import { errorMessage } from "@/services/api-client";
import { useReports, useSessions, useSystemStatus } from "@/services/queries";
import type { DiagnosticSession } from "@/types/api";
import { formatDateTime, formatRelative, humanize } from "@/utilities/format";

function Stat({ label, value, detail }: { label: string; value: ReactNode; detail?: ReactNode }) {
  return (
    <div className="rounded-lg border border-line bg-surface px-4 py-3">
      <div className="text-2xs font-semibold uppercase tracking-wide text-text-3">{label}</div>
      <div className="mt-1 font-mono text-xl tabular text-text">{value}</div>
      {detail && <div className="mt-0.5 truncate text-xs text-text-2">{detail}</div>}
    </div>
  );
}

const WAITING = ["WAITING_FOR_TECHNICIAN", "WAITING_FOR_MEASUREMENT", "REVIEWING_RESULTS"] as const;

export function OverviewPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const status = useSystemStatus();
  const sessions = useSessions({ scope: "active" });
  const reports = useReports();
  const [creating, setCreating] = useState(false);

  const counts = status.data?.sessions_by_status ?? {};
  const waiting = WAITING.reduce((n, s) => n + (counts[s] ?? 0), 0);
  const closed = (counts.COMPLETED ?? 0) + (counts.INCONCLUSIVE ?? 0);
  const active = (sessions.data ?? []).filter((s) => !s.is_terminal);

  const sessionColumns = [
    {
      key: "title",
      header: t("sessions.colTitle"),
      cell: (s: DiagnosticSession) => (
        <div className="min-w-0">
          <div className="truncate font-medium">{s.title}</div>
          <div className="truncate text-xs text-text-3">{s.device_name}</div>
        </div>
      ),
    },
    { key: "status", header: t("sessions.colStatus"), cell: (s: DiagnosticSession) => <SessionStatusBadge status={s.status} /> },
    {
      key: "instrument",
      header: t("sessions.colInstrument"),
      cell: (s: DiagnosticSession) => <SourceTag source={s.is_simulated ? "simulated" : "manual_entry"} />,
    },
    {
      key: "updated",
      header: t("sessions.colUpdated"),
      cell: (s: DiagnosticSession) => <span className="text-xs text-text-2">{formatRelative(s.updated_at)}</span>,
    },
  ];

  return (
    <div className="flex flex-col gap-3 p-5">
      <PageHeader
        title={t("overview.title")}
        description={t("overview.description")}
        actions={
          <Button variant="primary" icon={<Plus size={14} />} onClick={() => setCreating(true)}>
            {t("sessions.new")}
          </Button>
        }
      />
      {status.isError && <ErrorState title={errorMessage(status.error)} onRetry={() => void status.refetch()} />}
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <Stat label={t("overview.activeSessions")} value={status.data?.active_sessions ?? "-"} />
        <Stat label={t("overview.awaitingTechnician")} value={status.data ? waiting : "-"} />
        <Stat label={t("overview.closedSessions")} value={status.data ? closed : "-"} />
        <Stat
          label={t("overview.defaultModel")}
          value={<span className="text-base">{status.data?.default_model?.display_name ?? t("overview.noDefaultModel")}</span>}
          detail={status.data?.default_model ? `${status.data.default_model.provider_display_name} - ${status.data.default_model.model_identifier}` : undefined}
        />
      </div>

      <div className="grid min-h-0 grid-cols-1 gap-3 xl:grid-cols-[1fr_360px]">
        <div className="flex min-w-0 flex-col gap-3">
          <Panel title={t("overview.activeSessions")} flush>
            {sessions.isLoading ? (
              <LoadingState />
            ) : (
              <DataTable
                columns={sessionColumns}
                rows={active}
                rowKey={(s) => s.id}
                onRowClick={(s) => navigate(`/sessions/${s.id}`)}
                caption={t("overview.activeSessions")}
                empty={
                  <EmptyState
                    title={t("overview.noSessions")}
                    description={t("overview.noSessionsBody")}
                    action={<Button onClick={() => setCreating(true)}>{t("sessions.new")}</Button>}
                  />
                }
              />
            )}
          </Panel>
          <Panel title={t("overview.recentReports")} flush>
            {(reports.data ?? []).length === 0 ? (
              <EmptyState title={t("overview.noReports")} />
            ) : (
              <ul className="divide-y divide-line">
                {(reports.data ?? []).slice(0, 6).map((r) => (
                  <li key={r.report_id}>
                    <button
                      className="flex w-full items-center gap-3 px-3 py-2 text-start hover:bg-hover"
                      onClick={() => navigate(`/reports/${r.session_id}`)}
                    >
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[13px] font-medium">{r.title}</div>
                        <div className="truncate text-xs text-text-3">{r.summary ?? r.device_name}</div>
                      </div>
                      {r.contains_simulated_data && <SourceTag source="simulated" />}
                      <OutcomeBadge outcome={r.outcome} />
                      <span className="w-32 shrink-0 text-end text-xs text-text-3">{formatDateTime(r.generated_at)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
        <div className="flex flex-col gap-3">
          <Panel title={t("overview.instruments")} flush>
            <ul className="divide-y divide-line">
              {(status.data?.instruments ?? []).map((i) => (
                <li key={i.instrument_id} className="flex items-center justify-between gap-2 px-3 py-2">
                  <div className="min-w-0">
                    <div className="truncate text-[13px]">{i.name}</div>
                    <div className="font-mono text-2xs text-text-3">{i.instrument_id}</div>
                  </div>
                  <Badge
                    tone={i.connection_state === "connected" ? "ok" : i.driver_status === "not_implemented" ? "neutral" : "warn"}
                    dot
                  >
                    {i.driver_status === "not_implemented" ? "Driver not implemented" : humanize(i.connection_state)}
                  </Badge>
                </li>
              ))}
            </ul>
          </Panel>
          <Panel title={t("overview.system")}>
            {status.data ? (
              <KeyValueList
                items={[
                  [t("overview.backend"), <span className="font-mono text-xs">{status.data.version}</span>],
                  [t("overview.environment"), status.data.environment],
                  [
                    t("overview.encryption"),
                    <Badge tone={status.data.credential_encryption === "configured" ? "ok" : "danger"}>
                      {humanize(status.data.credential_encryption)}
                    </Badge>,
                  ],
                  [t("overview.prompt"), <span className="font-mono text-xs">{status.data.prompt_version}</span>],
                ]}
              />
            ) : (
              <LoadingState />
            )}
          </Panel>
        </div>
      </div>
      <NewSessionDialog open={creating} onClose={() => setCreating(false)} />
    </div>
  );
}
