# MCP adapter (design, not implemented)

Goal: expose FixWithClicks tools to Model Context Protocol clients (for example Claude Code) without creating a second path to instruments.

## Design

- A separate MCP server process that talks to the backend REST API with a normal user account; it holds no database access and no provider keys.
- Phase 1 (read-only): list the tool registry and safety rules, read sessions, events, measurements, diagnoses and reports, look up components.
- Phase 2 (operating sessions as an external "provider"): a session created with an `external` model configuration would accept tool calls through a backend endpoint that runs the same `ToolExecutor`, safety rules, technician requests and audit as native providers. The orchestrator stays the only component that changes session state.
- Instrument execution is never exposed as a raw MCP tool.

## Status

Not started. The internal tool registry is already independent of MCP (`GET /api/v1/tools` returns every definition with its schema), which is what the adapter will publish.
