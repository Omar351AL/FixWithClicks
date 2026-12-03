# Database schema

PostgreSQL 16 in all real deployments (SQLite is used only for fast unit tests). Schema changes go through Alembic (`backend/migrations`). Initial revision: `ccbe0f5ee89a`. Portable types: `Uuid` (native UUID on PostgreSQL), `JSONType` (JSONB on PostgreSQL), `UTCDateTime` (timezone-aware, always UTC). Naming conventions are set on the metadata so constraint names are deterministic.

## Tables

| Table | Purpose | Key columns |
|---|---|---|
| `users` | Accounts | `username` (unique, lower-case), `password_hash` (Argon2id), `role`, `is_active`, `token_version`, `preferred_language` |
| `refresh_tokens` | Rotating refresh tokens | `token_hash` (SHA-256, unique), `token_version`, `expires_at`, `revoked_at`, `replaced_by_id` |
| `audit_events` | Security/admin audit trail | `occurred_at`, `actor_user_id`, `action`, `outcome`, `target_type/id`, `ip_address`, `details` |
| `app_settings` | Admin settings documents | `key` (e.g. `diagnostic_policy`), `value` JSON |
| `model_configurations` | AI model configurations | `provider`, `model_identifier`, `enabled`, `is_default`, limits, `api_key_ciphertext`, `api_key_hint`, last test |
| `model_configuration_revisions` | Change history (no secrets) | `configuration_id`, `revision`, `change_type`, `snapshot` |
| `provider_call_logs` | Provider calls, latency, errors, tokens | `configuration_id`, `session_id`, `purpose`, `outcome`, `error_kind`, token counts |
| `diagnostic_sessions` | Session aggregate | `owner_id`, device and symptoms, `status`, `stage`, `outcome`, instrument mode/id, hidden `simulator_scenario_id`, `power_state`, `board_state`, model snapshot, `prompt_version`, counters, `version` (optimistic lock) |
| `session_events` | Ordered timeline | `(session_id, sequence)` unique, `event_type`, `actor`, `summary`, `payload` |
| `session_messages` | Provider-neutral conversation for model context | `(session_id, sequence)` unique, `role`, `content` |
| `tool_invocations` | Model tool calls and results | `(session_id, model_turn, call_index)` unique, `tool_name`, `arguments`, `status`, `result`, `reported_to_model` |
| `technician_requests` | Instructions awaiting the technician | `kind`, `instruction`, `details`, `status`, `response`, `responded_by/at` |
| `measurements` | Structured measurements | `sequence`, `source_type`, `measurement_type`, `value` (SI), `unit`, `display_value` (original), `overload`, `continuity`, range, probes, `uncertainty`, `quality`, `raw_response`, `calibration`, `power_state`, `board_state_revision` |
| `hypotheses` | Model hypotheses | `(session_id, key)` unique, `status`, `likelihood`, `rationale` |
| `observations` | Observations with evidence basis | `statement`, `basis`, `source`, `measurement_ids` |
| `diagnoses` | Model-submitted conclusions | `outcome`, `summary`, `root_cause`, `confidence`, components, evidence, alternatives, uncertainties, `superseded` |
| `repair_recommendations` | Repair actions and verification steps | `actions`, `verification_steps`, `safety_notes` |
| `diagnostic_reports` | Immutable report snapshots | `(session_id, version)` unique, `content` |

Child tables of `diagnostic_sessions` cascade on delete. `provider_call_logs.configuration_id` and `diagnostic_sessions.model_configuration_id` are set to NULL when a configuration is removed; sessions keep the provider/model names as snapshots.

## Measurement source types

`real_instrument`, `manual_entry`, `simulated`, `imported`. They are never mixed without labels: every API response, model tool result, report row and UI cell shows the source.

## Large data

Waveform and logic captures are not supported yet. When added, raw sample data will be stored outside the relational rows (object storage or a dedicated table with compressed blobs) and only validated summaries will be sent to models.
