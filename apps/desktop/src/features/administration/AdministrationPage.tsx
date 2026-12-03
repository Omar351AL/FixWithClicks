import { useState } from "react";
import { useTranslation } from "react-i18next";
import {
  Badge,
  DataTable,
  EmptyState,
  LoadingState,
  PageHeader,
  Panel,
  Tabs,
} from "@/design-system";
import { useAudit, useTools } from "@/services/queries";
import type { AuditEvent, ToolDescription } from "@/types/api";
import { formatDateTime, humanize } from "@/utilities/format";
import { ModelsAdmin } from "./ModelsAdmin";
import { PolicyAdmin } from "./PolicyAdmin";
import { UsersAdmin } from "./UsersAdmin";

type TabId = "models" | "users" | "policy" | "audit" | "tools";

function AuditLog() {
  const audit = useAudit();
  if (audit.isLoading) return <LoadingState />;
  return (
    <Panel title="Audit log" flush>
      <DataTable
        rows={audit.data ?? []}
        rowKey={(e: AuditEvent) => e.id}
        empty={<EmptyState title="No audit events" />}
        columns={[
          { key: "t", header: "Time", cell: (e: AuditEvent) => <span className="font-mono text-xs text-text-2">{formatDateTime(e.occurred_at)}</span> },
          { key: "a", header: "Action", cell: (e: AuditEvent) => <span className="font-mono text-xs">{e.action}</span> },
          {
            key: "o",
            header: "Outcome",
            cell: (e: AuditEvent) => <Badge tone={e.outcome === "success" ? "ok" : "danger"}>{e.outcome}</Badge>,
          },
          { key: "u", header: "Actor", cell: (e: AuditEvent) => <span className="text-xs">{e.actor_username ?? "-"}</span> },
          { key: "ip", header: "IP", cell: (e: AuditEvent) => <span className="font-mono text-2xs text-text-3">{e.ip_address ?? "-"}</span> },
          {
            key: "d",
            header: "Details",
            cell: (e: AuditEvent) => (
              <span className="line-clamp-1 font-mono text-2xs text-text-3">{Object.keys(e.details).length ? JSON.stringify(e.details) : ""}</span>
            ),
          },
        ]}
      />
    </Panel>
  );
}

function ToolRegistry() {
  const tools = useTools();
  if (tools.isLoading || !tools.data) return <LoadingState />;
  return (
    <div className="flex flex-col gap-3">
      <Panel title="Registered tools" flush>
        <DataTable
          rows={tools.data.tools}
          rowKey={(t: ToolDescription) => t.name}
          columns={[
            { key: "n", header: "Tool", cell: (t: ToolDescription) => <span className="font-mono text-xs">{t.name}</span> },
            { key: "c", header: "Category", cell: (t: ToolDescription) => <span className="text-xs">{humanize(t.category)}</span> },
            {
              key: "a",
              header: "Availability",
              cell: (t: ToolDescription) =>
                t.availability === "available" ? (
                  <Badge tone="ok" dot>Available</Badge>
                ) : (
                  <Badge title={t.unavailable_reason ?? undefined}>Unavailable</Badge>
                ),
            },
            {
              key: "s",
              header: "Safety prerequisites / reason",
              cell: (t: ToolDescription) => (
                <span className="text-2xs text-text-2">
                  {t.availability === "available" ? t.safety_prerequisites.join(", ") || "-" : t.unavailable_reason}
                </span>
              ),
            },
          ]}
        />
      </Panel>
      <Panel title="System safety rules (enforced in code)">
        <ul className="flex flex-col gap-1.5">
          {tools.data.safety_rules.map((r) => (
            <li key={r.rule_id} className="text-xs">
              <span className="font-mono text-text-3">{r.rule_id}</span> - {r.description}
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}

export function AdministrationPage() {
  const { t } = useTranslation();
  const [tab, setTab] = useState<TabId>("models");
  return (
    <div className="flex flex-col gap-3 p-5">
      <PageHeader title={t("admin.title")} description={t("admin.description")} />
      <Tabs
        ariaLabel={t("admin.title")}
        value={tab}
        onChange={setTab}
        tabs={[
          { id: "models", label: t("admin.models") },
          { id: "users", label: t("admin.users") },
          { id: "policy", label: t("admin.policy") },
          { id: "audit", label: t("admin.audit") },
          { id: "tools", label: t("admin.tools") },
        ]}
      />
      <div role="tabpanel">
        {tab === "models" && <ModelsAdmin />}
        {tab === "users" && <UsersAdmin />}
        {tab === "policy" && <PolicyAdmin />}
        {tab === "audit" && <AuditLog />}
        {tab === "tools" && <ToolRegistry />}
      </div>
    </div>
  );
}
