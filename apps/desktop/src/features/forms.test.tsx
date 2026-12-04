import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { AppShell } from "@/app/AppShell";
import { DataTable, Tabs } from "@/design-system";
import { validateModelDraft } from "@/features/administration/ModelConfigurationDialog";
import { validateSessionForm } from "@/features/sessions/NewSessionDialog";
import { administrator, jsonResponse, mockFetch, renderWithProviders, signIn, technician } from "@/test/utils";

const draft = {
  provider: "gemini", display_name: "Gemini", model_identifier: "gemini-x", enabled: true,
  max_output_tokens: "4096", temperature: "0.2", timeout_seconds: "60", max_retries: "2",
  api_key: "", clear_api_key: false, base_url: "", notes: "",
};

describe("form validation", () => {
  it("validates new sessions", () => {
    const base = {
      title: "ok title", device_name: "Board", board_identifier: "", device_description: "",
      reported_symptoms: "Relay never clicks", instrument_mode: "simulated" as const,
      simulator_scenario_id: "", model_configuration_id: "", instruction_language: "en" as const,
    };
    expect(validateSessionForm(base)).toHaveProperty("simulator_scenario_id");
    expect(validateSessionForm({ ...base, simulator_scenario_id: "RB4-S01" })).toEqual({});
    expect(validateSessionForm({ ...base, instrument_mode: "manual", title: "x" })).toHaveProperty("title");
  });

  it("requires an API key to enable a Gemini configuration", () => {
    expect(validateModelDraft(draft, false, true, false)).toHaveProperty("api_key");
    expect(validateModelDraft({ ...draft, api_key: "a-real-looking-key" }, false, true, false)).toEqual({});
    expect(validateModelDraft(draft, true, true, true)).toEqual({}); // existing stored key is kept
    expect(validateModelDraft({ ...draft, clear_api_key: true }, true, true, true)).toHaveProperty("api_key");
    expect(validateModelDraft({ ...draft, enabled: false }, false, true, false)).toEqual({});
    expect(validateModelDraft({ ...draft, model_identifier: "bad id!" }, false, false, false)).toHaveProperty("model_identifier");
    expect(validateModelDraft({ ...draft, max_output_tokens: "10" }, false, false, false)).toHaveProperty("max_output_tokens");
    // OpenAI-compatible providers need an endpoint URL.
    expect(validateModelDraft({ ...draft, api_key: "a-real-looking-key" }, false, true, false, true)).toHaveProperty("base_url");
    expect(validateModelDraft({ ...draft, api_key: "a-real-looking-key", base_url: "https://api.deepseek.com/v1" }, false, true, false, true)).toEqual({});
    expect(validateModelDraft({ ...draft, api_key: "a-real-looking-key", base_url: "https://x.com/v1?key=1" }, false, true, false, true)).toHaveProperty("base_url");
  });
});

describe("navigation by role", () => {
  const status = {
    version: "0.1.0", environment: "test", database: "ok", credential_encryption: "configured",
    default_model: null, prompt_version: "diagnostic-v1", sessions_by_status: {}, active_sessions: 0, instruments: [],
  };

  it("hides Administration from technicians", async () => {
    signIn(technician);
    mockFetch({ "GET /system/status": () => jsonResponse(status) });
    renderWithProviders(<AppShell />);
    expect(await screen.findByText("Not configured")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Administration/ })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Sessions/ })).toBeInTheDocument();
  });

  it("shows Administration to administrators", async () => {
    signIn(administrator);
    mockFetch({ "GET /system/status": () => jsonResponse(status) });
    renderWithProviders(<AppShell />);
    expect(await screen.findByRole("link", { name: /Administration/ })).toBeInTheDocument();
  });
});

describe("design system accessibility", () => {
  it("activates table rows from the keyboard", async () => {
    const onRow = vi.fn();
    renderWithProviders(
      <DataTable
        columns={[{ key: "n", header: "Name", cell: (r: { id: string }) => r.id }]}
        rows={[{ id: "row-1" }]}
        rowKey={(r) => r.id}
        onRowClick={onRow}
      />,
    );
    const row = screen.getByText("row-1").closest("tr");
    row?.focus();
    await userEvent.keyboard("{Enter}");
    expect(onRow).toHaveBeenCalledWith({ id: "row-1" });
  });

  it("moves between tabs with arrow keys", async () => {
    const onChange = vi.fn();
    renderWithProviders(
      <Tabs ariaLabel="Admin" value="a" onChange={onChange} tabs={[{ id: "a", label: "A" }, { id: "b", label: "B" }]} />,
    );
    screen.getByRole("tab", { name: "A" }).focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(onChange).toHaveBeenCalledWith("b");
    expect(screen.getByRole("tab", { name: "A" })).toHaveAttribute("aria-selected", "true");
  });
});
