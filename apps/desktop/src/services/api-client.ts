/**
 * HTTP client for the FixWithClicks API.
 *
 * - Attaches the in-memory access token.
 * - On 401 it performs one single-flight refresh and retries the request once.
 * - Normalises every failure into ApiError with a user-presentable message.
 */
import type { ApiErrorBody, TokenResponse } from "@/types/api";
import { useAuth } from "./auth-store";
import { usePreferences } from "./preferences";

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly code: string,
    public readonly details: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function apiBase(): string {
  return `${usePreferences.getState().backendUrl}/api/v1`;
}

let refreshInFlight: Promise<boolean> | null = null;

export async function refreshSession(token?: string): Promise<boolean> {
  const refreshToken = token ?? useAuth.getState().refreshToken;
  if (!refreshToken) return false;
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      try {
        const resp = await fetch(`${apiBase()}/auth/refresh`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: refreshToken }),
        });
        if (!resp.ok) {
          await useAuth.getState().signOut();
          return false;
        }
        await useAuth.getState().applyTokens((await resp.json()) as TokenResponse);
        return true;
      } catch {
        return false;
      } finally {
        setTimeout(() => {
          refreshInFlight = null;
        }, 0);
      }
    })();
  }
  return refreshInFlight;
}

async function parseError(resp: Response): Promise<ApiError> {
  let body: Partial<ApiErrorBody> | null = null;
  try {
    body = (await resp.json()) as ApiErrorBody;
  } catch {
    /* non-JSON error */
  }
  const err = body?.error;
  return new ApiError(
    err?.message ?? `Request failed with status ${resp.status}`,
    resp.status,
    err?.code ?? "http_error",
    err?.details ?? {},
  );
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  auth?: boolean;
  signal?: AbortSignal;
  raw?: boolean;
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, auth = true, signal, raw } = options;
  const doFetch = () => {
    const headers: Record<string, string> = {};
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const token = useAuth.getState().accessToken;
    if (auth && token) headers.Authorization = `Bearer ${token}`;
    return fetch(`${apiBase()}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  };
  let resp: Response;
  try {
    resp = await doFetch();
    if (resp.status === 401 && auth && useAuth.getState().refreshToken) {
      if (await refreshSession()) resp = await doFetch();
    }
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    throw new ApiError(
      `Cannot reach the FixWithClicks server at ${usePreferences.getState().backendUrl}.`,
      0,
      "network_error",
    );
  }
  if (!resp.ok) {
    const error = await parseError(resp);
    if (resp.status === 401 && auth) useAuth.getState().markSignedOut();
    throw error;
  }
  if (resp.status === 204) return undefined as T;
  if (raw) return (await resp.text()) as T;
  return (await resp.json()) as T;
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const problems = error.details?.problems;
    if (Array.isArray(problems) && problems.length) {
      const parts = problems.map((p) => (typeof p === "string" ? p : `${(p as { location?: string }).location}: ${(p as { message?: string }).message}`));
      return `${error.message}: ${parts.join("; ")}`;
    }
    return error.message;
  }
  if (error instanceof Error) return error.message;
  return "Unexpected error";
}
