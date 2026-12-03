# ADR 0007: Credential and token handling

- Status: Accepted
- Date: 2026-11-27

## Context

Provider API keys and user sessions must not leak through the UI, logs, commits or storage.

## Alternatives considered

Storing provider keys in the desktop; long-lived access tokens; refresh tokens in localStorage.

## Decision

Provider keys only on the backend, Fernet-encrypted with a deployment-managed key list (rotation supported), masked hints only. Short-lived JWT access tokens in memory; rotating refresh tokens stored hashed server-side with reuse detection; on the desktop the refresh token is kept only on request, in the OS credential store via a fixed Tauri command. Secret-redacting logs.

## Consequences

Losing the encryption key makes stored provider keys unusable (they must be re-entered).
