/** Formatting helpers. Dates use the user's locale; technical values stay verbatim. */

export function formatDateTime(iso: string | null | undefined, locale = "en-GB"): string {
  if (!iso) return "-";
  const d = new Date(iso);
  return d.toLocaleString(locale, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatTime(iso: string | null | undefined, locale = "en-GB"): string {
  if (!iso) return "-";
  return new Date(iso).toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function formatRelative(iso: string | null | undefined): string {
  if (!iso) return "-";
  const seconds = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  if (seconds < 60) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return `${Math.round(hours / 24)} d ago`;
}

export function formatNumber(n: number | null | undefined): string {
  if (n === null || n === undefined) return "-";
  return new Intl.NumberFormat("en-US").format(n);
}

/** Split "12.03 V" into value and unit for instrument-style display. */
export function splitReading(display: string): { value: string; unit: string } {
  const match = display.match(/^(-?[\d.]+)\s*(.*)$/);
  if (!match) return { value: display, unit: "" };
  return { value: match[1] ?? display, unit: match[2] ?? "" };
}

export function humanize(code: string | null | undefined): string {
  if (!code) return "-";
  const s = code.replace(/_/g, " ").toLowerCase();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

const FUNCTION_LABELS: Record<string, string> = {
  dc_voltage: "DC voltage",
  ac_voltage: "AC voltage",
  dc_current: "DC current",
  resistance: "Resistance",
  continuity: "Continuity",
  diode: "Diode test",
  capacitance: "Capacitance",
  frequency: "Frequency",
  waveform: "Waveform",
};

/** Instrument function label with correct technical capitalisation. */
export function functionLabel(code: string): string {
  return FUNCTION_LABELS[code] ?? humanize(code);
}
