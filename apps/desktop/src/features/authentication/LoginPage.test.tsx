import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { useAuth } from "@/services/auth-store";
import { jsonResponse, mockFetch, renderWithProviders, technician } from "@/test/utils";
import { LoginPage } from "./LoginPage";

describe("LoginPage", () => {
  beforeEach(() => useAuth.setState({ user: null, accessToken: null, refreshToken: null, status: "signed_out" }));

  it("validates required fields before calling the server", async () => {
    const fetch = mockFetch({});
    renderWithProviders(<LoginPage />);
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter your username and password.");
    expect(fetch).not.toHaveBeenCalled();
  });

  it("shows the server error message on bad credentials", async () => {
    mockFetch({
      "POST /auth/login": () =>
        jsonResponse({ error: { code: "invalid_credentials", message: "Invalid username or password", details: {} } }, 401),
    });
    renderWithProviders(<LoginPage />);
    await userEvent.type(screen.getByLabelText(/Username/), "tech");
    await userEvent.type(screen.getByLabelText(/Password/), "wrong-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Invalid username or password")).toBeInTheDocument();
    expect(useAuth.getState().status).toBe("signed_out");
  });

  it("signs in and keeps the access token in memory only", async () => {
    mockFetch({
      "POST /auth/login": () =>
        jsonResponse({
          token_type: "bearer",
          access_token: "acc",
          access_token_expires_at: "2030-01-01T00:00:00Z",
          refresh_token: "ref",
          refresh_token_expires_at: "2030-01-01T00:00:00Z",
          user: technician,
        }),
    });
    renderWithProviders(<LoginPage />);
    await userEvent.type(screen.getByLabelText(/Username/), "tech");
    await userEvent.type(screen.getByLabelText(/Password/), "Technician-Pass-2026!");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await screen.findByRole("button", { name: "Sign in" });
    expect(useAuth.getState().status).toBe("signed_in");
    expect(useAuth.getState().accessToken).toBe("acc");
    expect(JSON.stringify(localStorage)).not.toContain("acc");
    // Remembering is unavailable outside the desktop shell.
    expect(screen.getByRole("checkbox")).toBeDisabled();
  });
});
