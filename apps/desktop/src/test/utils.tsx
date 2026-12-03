import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { useAuth } from "@/services/auth-store";
import type { User } from "@/types/api";

export function renderWithProviders(ui: ReactElement, { route = "/" }: { route?: string } = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return {
    client,
    ...render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
      </QueryClientProvider>,
    ),
  };
}

export const technician: User = {
  id: "u-tech",
  username: "tech",
  display_name: "Bench Technician",
  role: "technician",
  is_active: true,
  preferred_language: "en",
  last_login_at: null,
  created_at: "2026-11-27T10:00:00Z",
};

export const administrator: User = { ...technician, id: "u-admin", username: "admin", display_name: "Admin", role: "administrator" };

export function signIn(user: User = technician) {
  useAuth.setState({ user, accessToken: "access-1", refreshToken: "refresh-1", status: "signed_in", remember: false });
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/** Route-based fetch mock: keys are "METHOD /path" (path after /api/v1). */
export function mockFetch(routes: Record<string, (init?: RequestInit) => Response | Promise<Response>>) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input));
    const path = url.pathname.replace(/^\/api\/v1/, "") + url.search;
    const method = init?.method ?? "GET";
    const handler = routes[`${method} ${path}`] ?? routes[`${method} ${url.pathname.replace(/^\/api\/v1/, "")}`];
    if (!handler) return jsonResponse({ error: { code: "not_mocked", message: `${method} ${path}`, details: {} } }, 404);
    return handler(init);
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}
