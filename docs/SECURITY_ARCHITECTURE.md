# Security architecture

## Authentication

- Passwords: Argon2id (`argon2-cffi` defaults), minimum 12 characters, rehash on login when parameters change. Unknown usernames are verified against a dummy hash to equalise timing; failure messages are generic.
- Access tokens: HS256 JWT, 15 minutes, carry user id, role and `token_version`. Kept in desktop memory only.
- Refresh tokens: 48-byte random, stored as SHA-256 hashes, 7 days, rotated on every use. Reusing a rotated token revokes the whole family (theft detection) by incrementing `token_version`. Logout revokes the token. On the desktop the refresh token is stored only if the user ticks "keep me signed in", in the OS credential store (Windows Credential Manager) via a fixed Tauri command; it is never in localStorage.
- Password change, role change, deactivation and admin password reset invalidate all tokens of the user.
- Login rate limiting: per username and per IP+username sliding window (default 5 attempts / 5 minutes), returning 429 with `retry_after_seconds`.

## Administrator bootstrap

No default credentials exist. The first administrator is created on the server with `fwc-admin create-admin --username <name>`; the password is read interactively (or from a named environment variable for automation) and never accepted as a command-line argument. The desktop shows instructions while no administrator exists. There is no public self-registration.

## Authorization

Roles: administrator (all permissions), technician (operate sessions). Every endpoint declares a permission dependency (`require_permission`). Technicians see and operate only their own sessions; others' sessions return 404. Administrators can view all sessions. The last active administrator cannot be demoted or disabled.

## Secrets

- Provider API keys: Fernet-encrypted at rest; never returned; masked hint only; revision history and audit details never include them.
- Server secrets (`FWC_JWT_SECRET`, `FWC_CREDENTIAL_ENCRYPTION_KEYS`, database password) come from the environment; production start-up fails if they are missing or weak.
- Logging: JSON formatter redacts keys named like password/secret/token/api_key/authorization/cookie and any registered secret string (JWT secret, encryption keys, decrypted provider keys). HTTP client loggers are kept at WARNING.
- Git: `.gitignore` excludes `.env*`, keys, local databases, uploads, logs and `.local/`. Test fixtures use obviously fake keys.

## Safety boundary for AI

Models cannot execute arbitrary commands. Tool arguments are validated against strict schemas; physical actions require technician confirmation; measurement restrictions (de-energised circuits) and the ban on active stimulus are enforced in code. See [DIAGNOSTIC_ENGINE.md](DIAGNOSTIC_ENGINE.md).

## Audit

`audit_events`: logins (success/failure/rate-limited), refresh-token reuse, logout, password changes, user creation/updates, model configuration create/update/delete/test/default, policy updates, instrument connect/disconnect, administrator bootstrap. Viewable by administrators.

## Transport and deployment

- Production traffic is HTTPS/WSS via the reverse proxy; the API container listens on 127.0.0.1 only; PostgreSQL is on a private Docker network.
- CORS allows only the desktop origins (Tauri) and the local dev server.
- WebSocket authentication uses a first message, so tokens never appear in URLs or proxy logs.
- Container runs as a non-root user with a read-only filesystem, no capabilities and `no-new-privileges`.
- Desktop CSP restricts scripts to the bundle; the Tauri shell exposes only credential and save-file commands.

## Known limitations

- Rate limiter, event bus and session runner are per-process (single API process supported).
- No MFA yet. No account lockout beyond rate limiting.
- Access tokens are not individually revocable before expiry (15 minutes), except through `token_version` bumps.
- The CSP allows `https:`/`wss:` connections to any host because the backend URL is user-configurable; restrict it at build time for a fixed deployment.
- Arbitrary custom provider endpoints are intentionally not supported yet (SSRF risk).
