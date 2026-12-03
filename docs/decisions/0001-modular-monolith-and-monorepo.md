# ADR 0001: Modular monolith in a monorepo

- Status: Accepted
- Date: 2026-11-27

## Context

The product spans a desktop app, a backend, instrument contracts, a simulator, future firmware and protocols. The core workflow is not validated yet, and the team is small.

## Alternatives considered

Microservices per domain; separate repositories per component; one Python package for everything.

## Decision

One repository. The backend is a single FastAPI application with domain packages (authentication, sessions, diagnostics, ai, ...). Instrument contracts (`fwc_instruments`) and the simulator (`fwc_simulator`) are separate installable packages with one-way dependencies (simulator -> instruments; backend -> both).

## Consequences

Simple deployment and refactoring; enforced boundaries for the hardware-facing packages so a future hardware bridge can reuse them without the backend. Scaling beyond one API process needs shared state (see ARCHITECTURE.md).
