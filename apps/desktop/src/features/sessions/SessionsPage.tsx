import { Plus, Search } from "lucide-react";
import { useDeferredValue, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";
import { OutcomeBadge, SessionStatusBadge, SourceTag } from "@/components/domain";
import {
  Button,
  DataTable,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  PageHeader,
  Panel,
  SegmentedControl,
  Select,
} from "@/design-system";
import { errorMessage } from "@/services/api-client";
import { useSessions } from "@/services/queries";
import type { DiagnosticSession, SessionStatus } from "@/types/api";
import { formatDateTime, humanize } from "@/utilities/format";
import { NewSessionDialog } from "./NewSessionDialog";

const STATUSES: SessionStatus[] = [
  "CREATED",
  "ANALYZING",
  "WAITING_FOR_TECHNICIAN",
  "WAITING_FOR_MEASUREMENT",
  "REVIEWING_RESULTS",
  "PAUSED",
  "COMPLETED",
  "INCONCLUSIVE",
  "FAILED",
  "CANCELLED",
];

export function SessionsPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [scope, setScope] = useState<"active" | "archived" | "all">("active");
  const [creating, setCreating] = useState(false);
  const deferredQ = useDeferredValue(q);
  const sessions = useSessions({ q: deferredQ, status, scope });

  const columns = [
    {
      key: "title",
      header: t("sessions.colTitle"),
      cell: (s: DiagnosticSession) => (
        <div className="min-w-0 py-1">
          <div className="truncate font-medium">{s.title}</div>
          <div className="truncate text-xs text-text-3">
            {s.device_name}
            {s.board_identifier && <span className="font-mono"> - {s.board_identifier}</span>}
          </div>
        </div>
      ),
    },
    {
      key: "status",
      header: t("sessions.colStatus"),
      cell: (s: DiagnosticSession) => (
        <div className="flex items-center gap-1.5">
          <SessionStatusBadge status={s.status} />
          <OutcomeBadge outcome={s.is_terminal ? s.outcome : null} />
        </div>
      ),
    },
    { key: "stage", header: "Stage", cell: (s: DiagnosticSession) => <span className="text-xs text-text-2">{humanize(s.stage)}</span> },
    {
      key: "instrument",
      header: t("sessions.colInstrument"),
      cell: (s: DiagnosticSession) => <SourceTag source={s.is_simulated ? "simulated" : "manual_entry"} />,
    },
    {
      key: "model",
      header: t("sessions.colModel"),
      cell: (s: DiagnosticSession) => <span className="text-xs text-text-2">{s.model_display_name ?? "-"}</span>,
    },
    {
      key: "measurements",
      header: "Readings",
      numeric: true,
      cell: (s: DiagnosticSession) => <span className="font-mono text-xs">{s.measurement_count}</span>,
    },
    {
      key: "updated",
      header: t("sessions.colUpdated"),
      cell: (s: DiagnosticSession) => <span className="text-xs text-text-2">{formatDateTime(s.updated_at)}</span>,
    },
  ];

  return (
    <div className="flex h-full flex-col p-5">
      <PageHeader
        title={t("sessions.title")}
        description={t("sessions.description")}
        actions={
          <Button variant="primary" icon={<Plus size={14} />} onClick={() => setCreating(true)}>
            {t("sessions.new")}
          </Button>
        }
      />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="relative w-80">
          <Search size={14} className="pointer-events-none absolute start-2.5 top-2 text-text-3" />
          <Input
            aria-label={t("common.search")}
            placeholder={t("sessions.searchPlaceholder")}
            className="ps-8"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </div>
        <Select aria-label={t("sessions.colStatus")} className="w-56" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">{t("sessions.allStatuses")}</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {t(`status.${s}`)}
            </option>
          ))}
        </Select>
        <SegmentedControl
          ariaLabel="Scope"
          value={scope}
          onChange={setScope}
          options={[
            { value: "active", label: t("sessions.scopeActive") },
            { value: "archived", label: t("sessions.scopeArchived") },
            { value: "all", label: t("sessions.scopeAll") },
          ]}
        />
      </div>
      <Panel flush className="min-h-0 flex-1" bodyClassName="overflow-auto">
        {sessions.isLoading ? (
          <LoadingState />
        ) : sessions.isError ? (
          <div className="p-3">
            <ErrorState title={errorMessage(sessions.error)} onRetry={() => void sessions.refetch()} />
          </div>
        ) : (
          <DataTable
            caption={t("sessions.title")}
            columns={columns}
            rows={sessions.data ?? []}
            rowKey={(s) => s.id}
            onRowClick={(s) => navigate(`/sessions/${s.id}`)}
            empty={<EmptyState title={t("sessions.empty")} />}
          />
        )}
      </Panel>
      <NewSessionDialog open={creating} onClose={() => setCreating(false)} />
    </div>
  );
}
