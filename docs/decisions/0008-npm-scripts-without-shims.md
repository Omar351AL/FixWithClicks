# ADR 0008: npm scripts call tools through node

- Status: Accepted
- Date: 2026-11-27

## Context

The project lives under a Windows path containing `&`. npm's `.cmd` shims and `npx` break because cmd.exe treats `&` as a command separator.

## Alternatives considered

Require a different folder name; use a different package manager.

## Decision

Every npm script invokes the tool's JavaScript entry point with `node node_modules/...`.

## Consequences

Works from any path; scripts are slightly more verbose. Do not use `npx` in documentation or scripts.
