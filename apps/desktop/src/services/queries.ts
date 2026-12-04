/** TanStack Query hooks: one place for every server read and mutation. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  AuditEvent,
  ComponentRecord,
  ComponentSummary,
  DiagnosticPolicy,
  DiagnosticSession,
  DiscoveredModel,
  Instrument,
  Measurement,
  ModelConfiguration,
  ProviderCall,
  ProviderDescriptor,
  Report,
  ReportSummary,
  ScenarioView,
  SessionDetail,
  SessionEvent,
  SystemStatus,
  ToolDescription,
  UsageSummary,
  User,
} from "@/types/api";
import { api } from "./api-client";

export const qk = {
  status: ["system-status"] as const,
  sessions: (filters: Record<string, string>) => ["sessions", filters] as const,
  session: (id: string) => ["session", id] as const,
  events: (id: string) => ["session", id, "events"] as const,
  measurements: (id: string) => ["session", id, "measurements"] as const,
  report: (id: string) => ["session", id, "report"] as const,
  reports: ["reports"] as const,
  scenarios: ["scenarios"] as const,
  models: ["models"] as const,
  instruments: ["instruments"] as const,
  components: (q: string) => ["components", q] as const,
  component: (id: string) => ["component", id] as const,
  tools: ["tools"] as const,
  providers: ["providers"] as const,
  adminModels: ["admin", "models"] as const,
  revisions: (id: string) => ["admin", "models", id, "revisions"] as const,
  providerCalls: ["admin", "provider-calls"] as const,
  usage: ["admin", "usage"] as const,
  users: ["admin", "users"] as const,
  policy: ["admin", "policy"] as const,
  audit: ["admin", "audit"] as const,
};

export const useSystemStatus = () =>
  useQuery({ queryKey: qk.status, queryFn: () => api<SystemStatus>("/system/status"), refetchInterval: 15_000 });

export function useSessions(filters: { q?: string; status?: string; scope?: string }) {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([k, v]) => v && params.set(k, v));
  return useQuery({
    queryKey: qk.sessions(Object.fromEntries(params)),
    queryFn: () => api<DiagnosticSession[]>(`/sessions?${params.toString()}`),
  });
}

export const useSessionDetail = (id: string, pollMs: number | false) =>
  useQuery({
    queryKey: qk.session(id),
    queryFn: () => api<SessionDetail>(`/sessions/${id}`),
    refetchInterval: pollMs,
  });

export const useSessionEventsList = (id: string) =>
  useQuery({ queryKey: qk.events(id), queryFn: () => api<SessionEvent[]>(`/sessions/${id}/events`) });

export const useMeasurements = (id: string) =>
  useQuery({ queryKey: qk.measurements(id), queryFn: () => api<Measurement[]>(`/sessions/${id}/measurements`) });

export const useReport = (sessionId: string, enabled = true) =>
  useQuery({
    queryKey: qk.report(sessionId),
    queryFn: () => api<Report>(`/sessions/${sessionId}/report`),
    enabled,
    retry: false,
  });

export const useReports = () => useQuery({ queryKey: qk.reports, queryFn: () => api<ReportSummary[]>("/reports") });
export const useScenarios = () =>
  useQuery({ queryKey: qk.scenarios, queryFn: () => api<ScenarioView[]>("/simulator/scenarios"), staleTime: Infinity });
export const useEnabledModels = () =>
  useQuery({ queryKey: qk.models, queryFn: () => api<ModelConfiguration[]>("/ai/models") });
export const useInstruments = () =>
  useQuery({ queryKey: qk.instruments, queryFn: () => api<Instrument[]>("/instruments") });
export const useComponents = (q: string) =>
  useQuery({ queryKey: qk.components(q), queryFn: () => api<ComponentSummary[]>(`/components?q=${encodeURIComponent(q)}`) });
export const useComponent = (id: string | null) =>
  useQuery({ queryKey: qk.component(id ?? ""), queryFn: () => api<ComponentRecord>(`/components/${id}`), enabled: !!id });
export const useTools = () =>
  useQuery({ queryKey: qk.tools, queryFn: () => api<{ tools: ToolDescription[]; safety_rules: { rule_id: string; description: string }[] }>("/tools"), staleTime: Infinity });
export const useProviders = () =>
  useQuery({ queryKey: qk.providers, queryFn: () => api<ProviderDescriptor[]>("/ai/providers"), staleTime: Infinity });
export const useAdminModels = () =>
  useQuery({ queryKey: qk.adminModels, queryFn: () => api<ModelConfiguration[]>("/admin/model-configurations") });
export const useRevisions = (id: string | null) =>
  useQuery({
    queryKey: qk.revisions(id ?? ""),
    queryFn: () => api<{ revision: number; change_type: string; changed_at: string; changed_by: string | null; snapshot: Record<string, unknown> }[]>(`/admin/model-configurations/${id}/revisions`),
    enabled: !!id,
  });
export const useProviderCalls = () =>
  useQuery({ queryKey: qk.providerCalls, queryFn: () => api<ProviderCall[]>("/admin/provider-calls?limit=50") });
export const useUsage = () => useQuery({ queryKey: qk.usage, queryFn: () => api<UsageSummary[]>("/admin/usage-summary") });
export const useUsers = () => useQuery({ queryKey: qk.users, queryFn: () => api<User[]>("/admin/users") });
export const usePolicy = () => useQuery({ queryKey: qk.policy, queryFn: () => api<DiagnosticPolicy>("/admin/policy") });
export const useAudit = () => useQuery({ queryKey: qk.audit, queryFn: () => api<AuditEvent[]>("/admin/audit-events?limit=200") });

/** Session lifecycle actions; each refreshes the session views. */
export function useSessionAction(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (action: "start" | "pause" | "resume" | "cancel" | "archive" | "unarchive") =>
      api<DiagnosticSession>(`/sessions/${sessionId}/${action}`, { method: "POST" }),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["session", sessionId] });
      void qc.invalidateQueries({ queryKey: ["sessions"] });
    },
  });
}

export function useRespond(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ requestId, body }: { requestId: string; body: Record<string, unknown> }) =>
      api(`/sessions/${sessionId}/requests/${requestId}/respond`, { method: "POST", body }),
    onSettled: () => void qc.invalidateQueries({ queryKey: ["session", sessionId] }),
  });
}

export function useAddNote(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (text: string) => api(`/sessions/${sessionId}/notes`, { method: "POST", body: { text } }),
    onSettled: () => void qc.invalidateQueries({ queryKey: qk.events(sessionId) }),
  });
}

export const discoverModels = (body: { provider: string; api_key?: string; base_url?: string; configuration_id?: string }) =>
  api<{ ok: boolean; message: string; models: DiscoveredModel[] }>("/admin/model-discovery", { method: "POST", body });
