import { useTranslation } from "react-i18next";
import { SourceTag } from "@/components/domain";
import { cx, DataTable, EmptyState, type Column } from "@/design-system";
import type { Measurement } from "@/types/api";
import { formatTime, functionLabel, splitReading } from "@/utilities/format";

export function ReadingValue({ m }: { m: Measurement }) {
  const { value, unit } = splitReading(m.display_value);
  return (
    <span className={cx("whitespace-nowrap font-mono tabular", m.overload ? "text-warn" : "text-text")}>
      <span className="text-[14px]">{value}</span>
      {unit && <span className="ms-1 text-xs text-text-2">{unit}</span>}
      {m.continuity === true && <span className="ms-2 text-2xs text-ok">BEEP</span>}
    </span>
  );
}

export function MeasurementTable({ measurements, highlight }: { measurements: Measurement[]; highlight?: string | null }) {
  const { t } = useTranslation();
  const columns: Column<Measurement>[] = [
    { key: "seq", header: "#", width: "3rem", cell: (m) => <span className="font-mono text-xs text-text-3">{m.sequence}</span> },
    { key: "fn", header: "Function", cell: (m) => <span className="whitespace-nowrap text-xs">{functionLabel(m.measurement_type)}</span> },
    {
      key: "probes",
      header: "Probes (+ / -)",
      cell: (m) => (
        <span className="whitespace-nowrap font-mono text-xs">
          <span className="text-probe-red">{m.positive_probe.ref}</span>
          <span className="text-text-3"> / </span>
          <span>{m.negative_probe.ref}</span>
        </span>
      ),
    },
    { key: "reading", header: "Reading", numeric: true, cell: (m) => <ReadingValue m={m} /> },
    { key: "range", header: "Range", cell: (m) => <span className="whitespace-nowrap font-mono text-2xs text-text-3">{m.instrument_range ?? "-"}</span> },
    { key: "power", header: "Power", cell: (m) => <span className="whitespace-nowrap text-xs text-text-2">{t(`power.${m.power_state}`)}</span> },
    { key: "source", header: "Source", cell: (m) => <SourceTag source={m.source_type} /> },
    { key: "time", header: "Time", cell: (m) => <span className="font-mono text-2xs text-text-3">{formatTime(m.measured_at)}</span> },
  ];
  return (
    <DataTable
      caption={t("workspace.measurements")}
      columns={columns}
      rows={[...measurements].reverse()}
      rowKey={(m) => m.id}
      selectedKey={highlight ?? null}
      empty={<EmptyState title={t("workspace.noMeasurements")} className="py-6" />}
    />
  );
}
