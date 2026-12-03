# ADR 0003: FastAPI, PostgreSQL and Alembic

- Status: Accepted
- Date: 2026-11-27

## Context

The backend needs typed validation, async I/O for provider calls and WebSockets, relational integrity for sessions/measurements, and controlled schema evolution.

## Alternatives considered

Django (heavier, sync-first ORM); Node backend (team and ecosystem fit for AI/electronics tooling is weaker); SQLite in production (no concurrency, no JSONB).

## Decision

FastAPI + Pydantic v2, SQLAlchemy 2 (async, typed models), asyncpg, PostgreSQL 16, Alembic migrations. Portable column types allow SQLite for fast unit tests; CI runs the suite on PostgreSQL too. Local development uses PostgreSQL binaries from the `pgserver` wheel (no admin rights).

## Consequences

Migrations are the only schema-change path (`alembic check` guards drift).
