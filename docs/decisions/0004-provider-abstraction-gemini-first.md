# ADR 0004: Provider-neutral AI layer, Gemini first, no automatic function calling

- Status: Accepted
- Date: 2026-11-27

## Context

Models must not be coupled to instruments or to one vendor. Tool execution must be validated and auditable.

## Alternatives considered

Use a vendor SDK's automatic function calling; adopt a third-party agent framework.

## Decision

A small provider-neutral interface (`AIProvider`) with normalised messages, tool calls and errors. Gemini via the official `google-genai` SDK with automatic function calling disabled; tool calls go to the orchestrator. Thought signatures are round-tripped; thought text is not stored. A deterministic mock provider enables offline tests. Other providers are registered as planned, not integrated. Model ids come from configuration only.

## Consequences

Adding a provider means implementing conversion and error mapping only. Live Gemini behaviour must still be verified with a real key.
