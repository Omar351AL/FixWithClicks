# services

| File | Purpose |
|---|---|
| `api-client.ts` | `api()` fetch wrapper: bearer token, single-flight refresh on 401 and one retry, normalised `ApiError` with user-presentable messages |
| `auth-store.ts` | Zustand auth state; access token in memory only |
| `secure-storage.ts` | Refresh token in the OS credential store via Tauri commands (no-op in a plain browser) |
| `queries.ts` | All TanStack Query hooks and mutations, query keys |
| `preferences.ts` | Non-secret preferences persisted locally (backend URL, theme, language) |
| `file-export.ts` | Save exported reports (native dialog in Tauri, download in a browser) |

Tests: `api-client.test.ts`.
