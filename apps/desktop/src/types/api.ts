/** Types mirroring the FixWithClicks backend API (v1). */

export type Role = "administrator" | "technician";

export interface User {
  id: string;
  username: string;
  display_name: string;
  role: Role;
  is_active: boolean;
  preferred_language: "en" | "ar";
  last_login_at: string | null;
  created_at: string;
}

export interface TokenResponse {
  token_type: "bearer";
  access_token: string;
  access_token_expires_at: string;
  refresh_token: string;
  refresh_token_expires_at: string;
  user: User;
}

export type SessionStatus =
  | "CREATED"
  | "ANALYZING"
  | "WAITING_FOR_TECHNICIAN"
  | "WAITING_FOR_MEASUREMENT"
  | "EXECUTING_TOOL"
  | "REVIEWING_RESULTS"
  | "PAUSED"
  | "COMPLETED"
  | "INCONCLUSIVE"
  | "FAILED"
  | "CANCELLED";

export type PowerState = "unknown" | "energized" | "de_energized";
export type SourceType = "simulated" | "manual_entry" | "real_instrument" | "imported";

export interface DiagnosticSession {
  id: string;
  owner_id: string;
  title: string;
  device_name: string;
  board_identifier: string | null;
  device_description: string | null;
  reported_symptoms: string;
  status: SessionStatus;
  status_reason: string | null;
  stage: string;
  outcome: string | null;
  instrument_mode: "simulated" | "manual";
  instrument_id: string;
  is_simulated: boolean;
  simulator_scenario_id: string | null;
  power_state: PowerState;
  board_state: { powered?: boolean; isolated_pins?: string[]; replaced_components?: string[] };
  model_configuration_id: string | null;
  provider: string | null;
  model_identifier: string | null;
  model_display_name: string | null;
  prompt_version: string | null;
  instruction_language: "en" | "ar";
  model_turns: number;
  tool_calls_count: number;
  input_tokens: number;
  output_tokens: number;
  measurement_count: number;
  last_error: string | null;
  created_at: string;
  updated_at: string;
  started_at: string | null;
  completed_at: string | null;
  archived_at: string | null;
  is_terminal: boolean;
}

export interface ProbeRef {
  designator: string;
  pin: string | null;
  label: string | null;
  ref: string;
  description: string;
}

export type RequestKind =
  | "probe_placement"
  | "manual_measurement"
  | "technician_action"
  | "confirmation"
  | "text_input"
  | "verification"
  | "review_conclusion";

export interface TechnicianRequest {
  id: string;
  session_id: string;
  tool_invocation_id: string | null;
  kind: RequestKind;
  title: string;
  instruction: string;
  details: Record<string, unknown> & {
    function?: string;
    function_label?: string;
    positive?: ProbeRef;
    negative?: ProbeRef;
    purpose?: string;
    steps?: string[];
    requires_de_energized?: boolean;
    accepted_units?: string[];
    source_type?: SourceType;
    action_kind?: string;
    target?: string | null;
    reason?: string;
    confirmation_label?: string;
    safety_note?: string | null;
    checks?: string[];
    proposed_outcome?: string;
    input_label?: string;
  };
  status: "pending" | "completed" | "declined" | "cancelled";
  response: Record<string, unknown> | null;
  responded_at: string | null;
  created_at: string;
}

export interface FaultyComponent {
  designator: string;
  failure_mode: string;
  status: "confirmed" | "suspected";
}

export interface Evidence {
  statement: string;
  basis: "observed" | "confirmed_fact" | "interpretation";
  measurement_ids: string[];
}

export interface Diagnosis {
  id: string;
  outcome: "fault_confirmed" | "fault_suspected" | "no_fault_found" | "inconclusive";
  summary: string;
  root_cause: string | null;
  confidence: "low" | "medium" | "high";
  faulty_components: FaultyComponent[];
  supporting_evidence: Evidence[];
  alternative_explanations: string[];
  remaining_uncertainties: string[];
  created_at: string;
  generated_by: "model";
}

export interface Hypothesis {
  key: string;
  title: string;
  description: string | null;
  status: "proposed" | "supported" | "weakened" | "refuted" | "confirmed";
  likelihood: "low" | "medium" | "high";
  rationale: string | null;
  evidence_measurement_ids: string[];
  updated_at: string;
}

export interface Observation {
  id: string;
  statement: string;
  basis: Evidence["basis"];
  source: string;
  measurement_ids: string[];
  created_at: string;
}

export interface RepairAction {
  action: string;
  component: string | null;
  details: string | null;
  priority: "required" | "recommended" | "optional";
}

export interface Repair {
  id: string;
  actions: RepairAction[];
  verification_steps: string[];
  safety_notes: string | null;
  created_at: string;
}

export interface SessionDetail {
  session: DiagnosticSession;
  pending_request: TechnicianRequest | null;
  diagnosis: Diagnosis | null;
  hypotheses: Hypothesis[];
  observations: Observation[];
  repairs: Repair[];
  latest_report_version: number | null;
}

export interface Measurement {
  id: string;
  session_id: string;
  sequence: number;
  instrument_id: string;
  source_type: SourceType;
  measurement_type: string;
  value: number | null;
  unit: string;
  display_value: string;
  overload: boolean;
  continuity: boolean | null;
  instrument_range: string | null;
  positive_probe: ProbeRef;
  negative_probe: ProbeRef;
  purpose: string | null;
  power_state: PowerState;
  measured_at: string;
}

export interface SessionEvent {
  id: string;
  session_id: string;
  sequence: number;
  occurred_at: string;
  event_type: string;
  actor: "system" | "model" | "technician" | "instrument";
  summary: string;
  payload: Record<string, unknown>;
}

export interface ScenarioView {
  scenario_id: string;
  title: string;
  board_id: string;
  device_name: string;
  reported_symptoms: string;
  bench_setup: string;
  notes_for_technician: string;
}

export interface Instrument {
  instrument_id: string;
  name: string;
  kind: string;
  manufacturer: string;
  model: string;
  transport: string;
  source_type: SourceType;
  functions: string[];
  function_labels: Record<string, string>;
  driver_status: "available" | "not_implemented";
  connection_state: "connected" | "disconnected" | "unavailable";
  firmware_version: string | null;
  serial_number: string | null;
  remote_function_selection: boolean;
  remote_trigger: boolean;
  waveform_capture: boolean;
  notes: string;
}

export interface ProviderDescriptor {
  kind: string;
  display_name: string;
  implemented: boolean;
  requires_api_key: boolean;
  requires_base_url: boolean;
  base_url_presets: { label: string; base_url: string }[];
  supports_sampling: boolean;
  capabilities: string[];
  notes: string;
  default_model_hint: string | null;
}

export interface ModelConfiguration {
  id: string;
  provider: string;
  provider_display_name: string;
  display_name: string;
  model_identifier: string;
  enabled: boolean;
  is_default: boolean;
  capabilities: string[];
  base_url: string | null;
  max_output_tokens?: number;
  temperature?: number | null;
  top_p?: number | null;
  timeout_seconds?: number;
  max_retries?: number;
  has_api_key?: boolean;
  api_key_hint?: string | null;
  notes?: string | null;
  last_test_at?: string | null;
  last_test_outcome?: "success" | "failure" | null;
  last_test_message?: string | null;
}

export interface DiscoveredModel {
  identifier: string;
  display_name: string | null;
  description: string | null;
  input_token_limit: number | null;
  output_token_limit: number | null;
}

export interface ProviderCall {
  id: string;
  configuration_id: string | null;
  session_id: string | null;
  provider: string;
  model_identifier: string;
  purpose: string;
  started_at: string;
  duration_ms: number;
  outcome: "success" | "error";
  error_kind: string | null;
  error_message: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
}

export interface UsageSummary {
  configuration_id: string | null;
  provider: string;
  model_identifier: string;
  calls: number;
  errors: number;
  input_tokens: number;
  output_tokens: number;
  last_call_at: string | null;
}

export interface DiagnosticPolicy {
  max_model_turns_per_session: number;
  max_tool_calls_per_session: number;
  max_tokens_per_session: number;
  max_consecutive_text_turns: number;
  allow_provider_fallback: boolean;
  fallback_model_configuration_id: string | null;
}

export interface AuditEvent {
  id: string;
  occurred_at: string;
  actor_username: string | null;
  action: string;
  outcome: string;
  target_type: string | null;
  target_id: string | null;
  ip_address: string | null;
  details: Record<string, unknown>;
}

export interface ComponentSummary {
  id: string;
  part_number: string;
  manufacturer: string;
  category: string;
  description: string;
  verification_status: string;
}

export interface ComponentRecord extends ComponentSummary {
  aliases: string[];
  packages: { package: string; pins: { pin: string; name: string; function: string }[] }[];
  characteristics: {
    parameter: string;
    symbol: string;
    conditions: string;
    min: number | null;
    typ: number | null;
    max: number | null;
    unit: string;
    source_ref: string;
  }[];
  test_procedures: { title: string; steps: string[]; notes: string }[];
  sources: { id: string; title: string; publisher: string; document_id: string; url: string | null }[];
  verification_note: string;
}

export interface ToolDescription {
  name: string;
  category: string;
  description: string;
  availability: "available" | "unavailable";
  unavailable_reason: string | null;
  safety_prerequisites: string[];
  required_capabilities: string[];
  timeout_seconds: number;
}

export interface ReportSummary {
  report_id: string;
  session_id: string;
  version: number;
  generated_at: string;
  title: string;
  device_name: string;
  status: SessionStatus;
  outcome: string | null;
  summary: string | null;
  contains_simulated_data: boolean;
}

export interface ReportContent {
  format_version: string;
  generator: string;
  session: {
    id: string;
    title: string;
    status: SessionStatus;
    outcome: string | null;
    technician: string | null;
    created_at: string;
    started_at: string | null;
    completed_at: string | null;
    model_turns: number;
    tool_calls: number;
  };
  device: { name: string; board_identifier: string | null; description: string | null };
  reported_fault: string;
  instruments: { instrument_id: string; mode: string; measurement_source_types: string[]; contains_simulated_data: boolean };
  ai_model: { provider: string | null; model_identifier: string | null; display_name: string | null; prompt_version: string | null };
  measurements: Measurement[];
  procedures: { turn: number; tool: string; status: string; summary: string }[];
  technician_actions: { title: string; status: string; note: string | null }[];
  observations: { statement: string; basis: string; source: string }[];
  hypotheses: { key: string; title: string; status: string; likelihood: string; rationale: string | null }[];
  diagnosis:
    | (Omit<Diagnosis, "id" | "created_at" | "supporting_evidence"> & { evidence: Evidence[] })
    | null;
  repair_recommendations: { actions: RepairAction[]; verification_steps: string[]; safety_notes: string | null }[];
  post_repair_verification: { instruction: string; checks: string[]; status: string; response: Record<string, unknown> | null }[];
  disclaimers: string[];
}

export interface Report {
  id: string;
  session_id: string;
  version: number;
  generated_at: string;
  content: ReportContent;
}

export interface SystemStatus {
  version: string;
  environment: string;
  database: string;
  credential_encryption: "configured" | "not_configured";
  default_model: ModelConfiguration | null;
  prompt_version: string;
  sessions_by_status: Partial<Record<SessionStatus, number>>;
  active_sessions: number;
  instruments: Pick<Instrument, "instrument_id" | "name" | "connection_state" | "driver_status" | "source_type">[];
}

export interface ApiErrorBody {
  error: { code: string; message: string; details: Record<string, unknown> };
}
