import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { jsonResponse, mockFetch, renderWithProviders, signIn } from "@/test/utils";
import type { DiagnosticSession, Measurement, SessionDetail, TechnicianRequest } from "@/types/api";
import { InstructionPanel } from "./InstructionPanel";
import { MeasurementTable } from "./MeasurementTable";

const session: DiagnosticSession = {
  id: "s1", owner_id: "u-tech", title: "Bench", device_name: "Relay board", board_identifier: "FWC-RB4",
  device_description: null, reported_symptoms: "K1 never clicks", status: "WAITING_FOR_TECHNICIAN",
  status_reason: null, stage: "investigation", outcome: null, instrument_mode: "simulated",
  instrument_id: "sim-dmm-01", is_simulated: true, simulator_scenario_id: "RB4-S02", power_state: "energized",
  board_state: {}, model_configuration_id: "m1", provider: "mock", model_identifier: "fwc-mock",
  model_display_name: "Mock", prompt_version: "diagnostic-v1", instruction_language: "en", model_turns: 2,
  tool_calls_count: 2, input_tokens: 0, output_tokens: 0, measurement_count: 0, last_error: null,
  created_at: "2026-11-27T10:00:00Z", updated_at: "2026-11-27T10:00:00Z", started_at: null,
  completed_at: null, archived_at: null, is_terminal: false,
};

const probe = (ref: string, description: string) => ({ designator: ref, pin: null, label: null, ref, description });

function request(kind: TechnicianRequest["kind"], details: TechnicianRequest["details"] = {}): TechnicianRequest {
  return {
    id: "r1", session_id: "s1", tool_invocation_id: "i1", kind, title: "DC voltage: U1.16 to TP1",
    instruction: "Do it", details, status: "pending", response: null, responded_at: null,
    created_at: "2026-11-27T10:00:00Z",
  };
}

const detail = (pending: TechnicianRequest | null, overrides: Partial<DiagnosticSession> = {}): SessionDetail => ({
  session: { ...session, ...overrides }, pending_request: pending, diagnosis: null, hypotheses: [],
  observations: [], repairs: [], latest_report_version: null,
});

describe("InstructionPanel", () => {
  beforeEach(() => signIn());

  it("shows probe placement with both probes and confirms", async () => {
    const fetch = mockFetch({ "POST /sessions/s1/requests/r1/respond": () => jsonResponse({}) });
    renderWithProviders(
      <InstructionPanel
        detail={detail(request("probe_placement", {
          function_label: "DC voltage",
          positive: probe("U1.16", "U1 pin 16 (OUT1)"),
          negative: probe("TP1", "TP1"),
          purpose: "Check the driver output",
          steps: ["Set the meter to DC voltage."],
          source_type: "simulated",
        }))}
      />,
    );
    expect(screen.getByText("U1 pin 16 (OUT1)")).toBeInTheDocument();
    expect(screen.getByText("Simulated")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Probes in place/ }));
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    const body = JSON.parse(String((fetch.mock.calls[0]?.[1] as RequestInit).body));
    expect(body).toEqual({ action: "confirm" });
  });

  it("requires a numeric reading or OL for manual entry and supports Ctrl+Enter", async () => {
    const fetch = mockFetch({ "POST /sessions/s1/requests/r1/respond": () => jsonResponse({}) });
    renderWithProviders(
      <InstructionPanel
        detail={detail(request("manual_measurement", {
          function: "dc_voltage", function_label: "DC voltage", accepted_units: ["V", "mV"],
          positive: probe("TP2", "TP2"), negative: probe("TP1", "TP1"),
        }), { status: "WAITING_FOR_MEASUREMENT" })}
      />,
    );
    const submit = screen.getByRole("button", { name: "Submit reading" });
    expect(submit).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Reading"), "abc");
    expect(submit).toBeDisabled();
    await userEvent.clear(screen.getByLabelText("Reading"));
    await userEvent.type(screen.getByLabelText("Reading"), "11.98");
    expect(submit).toBeEnabled();
    fireEvent.keyDown(window, { key: "Enter", ctrlKey: true });
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1));
    const body = JSON.parse(String((fetch.mock.calls[0]?.[1] as RequestInit).body));
    expect(body).toMatchObject({ action: "submit", value: 11.98, unit: "V", overload: false });
  });

  it("requires a note before continuing the investigation", async () => {
    mockFetch({ "POST /sessions/s1/requests/r1/respond": () => jsonResponse({}) });
    renderWithProviders(
      <InstructionPanel detail={detail(request("review_conclusion", { proposed_outcome: "completed" }), { status: "REVIEWING_RESULTS" })} />,
    );
    const cont = screen.getByRole("button", { name: "Continue investigation" });
    expect(cont).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/investigated further/), "Check K1 contacts");
    expect(cont).toBeEnabled();
  });

  it("offers to start a new session", () => {
    renderWithProviders(<InstructionPanel detail={detail(null, { status: "CREATED" })} />);
    expect(screen.getByRole("button", { name: "Start diagnosis" })).toBeInTheDocument();
  });

  it("shows the failure reason and a resume action", () => {
    renderWithProviders(
      <InstructionPanel detail={detail(null, { status: "FAILED", status_reason: "Model provider error (authentication)" })} />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Model provider error (authentication)");
    expect(screen.getByRole("button", { name: "Resume" })).toBeInTheDocument();
  });
});

describe("MeasurementTable", () => {
  it("labels simulated data and highlights overload", () => {
    const m: Measurement = {
      id: "m1", session_id: "s1", sequence: 1, instrument_id: "sim-dmm-01", source_type: "simulated",
      measurement_type: "resistance", value: null, unit: "ohm", display_value: "OL", overload: true,
      continuity: null, instrument_range: "60 MOhm", positive_probe: probe("K1.A1", "K1 pin A1"),
      negative_probe: probe("K1.A2", "K1 pin A2"), purpose: null, power_state: "de_energized",
      measured_at: "2026-11-27T10:00:00Z",
    };
    renderWithProviders(<MeasurementTable measurements={[m]} />);
    expect(screen.getByText("Simulated")).toBeInTheDocument();
    expect(screen.getByText("OL")).toHaveClass("text-[14px]");
    expect(screen.getByText("K1.A1")).toBeInTheDocument();
    expect(screen.getByText("De-energised")).toBeInTheDocument();
  });
});
