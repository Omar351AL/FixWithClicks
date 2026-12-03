import { beforeEach, describe, expect, it } from "vitest";
import { jsonResponse, mockFetch, signIn, technician } from "@/test/utils";
import { api, ApiError, errorMessage } from "./api-client";
import { useAuth } from "./auth-store";

const tokens = (n: number) => ({
  token_type: "bearer",
  access_token: `access-${n}`,
  access_token_expires_at: "2030-01-01T00:00:00Z",
  refresh_token: `refresh-${n}`,
  refresh_token_expires_at: "2030-01-01T00:00:00Z",
  user: technician,
});

describe("api client", () => {
  beforeEach(() => signIn());

  it("attaches the bearer token", async () => {
    const fetch = mockFetch({ "GET /auth/me": () => jsonResponse(technician) });
    await api("/auth/me");
    const init = fetch.mock.calls[0]?.[1] as RequestInit;
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer access-1");
  });

  it("refreshes once on 401 and retries the request", async () => {
    let meCalls = 0;
    let refreshCalls = 0;
    mockFetch({
      "GET /auth/me": (init) => {
        meCalls += 1;
        const auth = (init?.headers as Record<string, string>).Authorization;
        return auth === "Bearer access-2" ? jsonResponse(technician) : jsonResponse({ error: { code: "invalid_token", message: "expired", details: {} } }, 401);
      },
      "POST /auth/refresh": () => {
        refreshCalls += 1;
        return jsonResponse(tokens(2));
      },
    });
    const [a, b] = await Promise.all([api("/auth/me"), api("/auth/me")]);
    expect(a).toEqual(technician);
    expect(b).toEqual(technician);
    expect(refreshCalls).toBe(1); // single-flight refresh
    expect(meCalls).toBe(4);
    expect(useAuth.getState().accessToken).toBe("access-2");
  });

  it("signs out when the refresh token is rejected", async () => {
    mockFetch({
      "GET /sessions": () => jsonResponse({ error: { code: "invalid_token", message: "expired", details: {} } }, 401),
      "POST /auth/refresh": () => jsonResponse({ error: { code: "invalid_token", message: "revoked", details: {} } }, 401),
    });
    await expect(api("/sessions")).rejects.toBeInstanceOf(ApiError);
    expect(useAuth.getState().status).toBe("signed_out");
    expect(useAuth.getState().accessToken).toBeNull();
  });

  it("normalises network failures and validation problems", async () => {
    mockFetch({});
    globalThis.fetch = (() => Promise.reject(new TypeError("Failed to fetch"))) as typeof fetch;
    await expect(api("/health", { auth: false })).rejects.toMatchObject({ code: "network_error", status: 0 });
    const err = new ApiError("Request validation failed", 422, "validation_failed", {
      problems: [{ location: "body.title", message: "too short" }],
    });
    expect(errorMessage(err)).toBe("Request validation failed: body.title: too short");
  });
});
