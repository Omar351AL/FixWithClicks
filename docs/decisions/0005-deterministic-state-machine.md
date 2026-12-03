# ADR 0005: Deterministic session state machine and single orchestration path

- Status: Accepted
- Date: 2026-11-27

## Context

Session state must survive restarts and must never be inferred from model text. Physical actions must not be duplicated by retries or reconnects.

## Alternatives considered

Agent loop that keeps state in the conversation; event-sourced sessions.

## Decision

Explicit statuses and a transition table; the orchestrator is the only component that executes tools and changes status. Each step commits. Technician requests are single-use. Sessions carry an optimistic `version` column. On restart, running sessions are paused, not resumed automatically.

## Consequences

Predictable behaviour and testable transitions; resuming always requires a person when work was interrupted.
