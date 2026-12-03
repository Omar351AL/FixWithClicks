import { BookOpen, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import {
  Callout,
  cx,
  DataTable,
  EmptyState,
  Input,
  LoadingState,
  PageHeader,
  Panel,
} from "@/design-system";
import { useComponent, useComponents } from "@/services/queries";
import type { ComponentRecord } from "@/types/api";

const fmt = (v: number | null) => (v === null ? "" : String(v));

function ComponentDetail({ record }: { record: ComponentRecord }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col gap-3">
      <div>
        <div className="flex items-baseline gap-3">
          <h2 className="font-mono text-lg font-semibold">{record.part_number}</h2>
          <span className="text-xs text-text-3">{record.manufacturer}</span>
        </div>
        <p className="text-xs text-text-2">{record.category}</p>
        <p className="mt-2 text-[13px]">{record.description}</p>
        {record.aliases.length > 0 && (
          <p className="mt-1 font-mono text-2xs text-text-3">Aliases: {record.aliases.join(", ")}</p>
        )}
      </div>
      {record.verification_status !== "verified" && (
        <Callout tone="warn" icon={<TriangleAlert size={14} />} title={t("components.unverified")}>
          {record.verification_note}
        </Callout>
      )}
      {record.packages.map((p) => (
        <Panel key={p.package} title={`${t("components.pinout")} - ${p.package}`} flush>
          <DataTable
            columns={[
              { key: "pin", header: "Pin", width: "4rem", cell: (r) => <span className="font-mono">{r.pin}</span> },
              { key: "name", header: "Name", width: "6rem", cell: (r) => <span className="font-mono text-xs">{r.name}</span> },
              { key: "fn", header: "Function", cell: (r) => <span className="text-xs">{r.function}</span> },
            ]}
            rows={p.pins}
            rowKey={(r) => r.pin}
          />
        </Panel>
      ))}
      <Panel title={t("components.characteristics")} flush>
        <DataTable
          columns={[
            {
              key: "param",
              header: "Parameter",
              cell: (c) => (
                <div>
                  <div className="text-xs">{c.parameter}</div>
                  {c.conditions && <div className="text-2xs text-text-3">{c.conditions}</div>}
                </div>
              ),
            },
            { key: "sym", header: "Symbol", cell: (c) => <span className="font-mono text-xs">{c.symbol}</span> },
            { key: "min", header: "Min", numeric: true, cell: (c) => <span className="font-mono text-xs">{fmt(c.min)}</span> },
            { key: "typ", header: "Typ", numeric: true, cell: (c) => <span className="font-mono text-xs">{fmt(c.typ)}</span> },
            { key: "max", header: "Max", numeric: true, cell: (c) => <span className="font-mono text-xs">{fmt(c.max)}</span> },
            { key: "unit", header: "Unit", cell: (c) => <span className="font-mono text-xs">{c.unit}</span> },
            { key: "src", header: "Source", cell: (c) => <span className="font-mono text-2xs text-text-3">{c.source_ref}</span> },
          ]}
          rows={record.characteristics}
          rowKey={(c) => `${c.parameter}-${c.conditions}`}
        />
      </Panel>
      <Panel title={t("components.procedures")}>
        <div className="flex flex-col gap-3">
          {record.test_procedures.map((p) => (
            <div key={p.title}>
              <h3 className="text-[13px] font-medium">{p.title}</h3>
              <ol className="mt-1 list-decimal ps-5 text-xs text-text-2">
                {p.steps.map((s, i) => (
                  <li key={i}>{s}</li>
                ))}
              </ol>
              {p.notes && <p className="mt-1 text-xs text-warn">{p.notes}</p>}
            </div>
          ))}
        </div>
      </Panel>
      <Panel title={t("components.sources")}>
        <ul className="flex flex-col gap-2">
          {record.sources.map((s) => (
            <li key={s.id} className="text-xs">
              <span className="font-mono text-text-3">[{s.id}]</span> {s.title} - {s.publisher}{" "}
              <span className="font-mono">{s.document_id}</span>
              {s.url && <div className="select-all font-mono text-2xs text-info">{s.url}</div>}
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}

export function ComponentLibraryPage() {
  const { t } = useTranslation();
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const list = useComponents(q);
  const detail = useComponent(selected);
  return (
    <div className="flex h-full flex-col p-5">
      <PageHeader title={t("components.title")} description={t("components.description")} />
      <div className="grid min-h-0 flex-1 grid-cols-[300px_1fr] gap-3">
        <Panel flush className="min-h-0" bodyClassName="flex min-h-0 flex-col">
          <div className="border-b border-line p-2">
            <Input aria-label={t("common.search")} placeholder={t("common.search")} value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <ul className="min-h-0 flex-1 overflow-y-auto">
            {(list.data ?? []).map((c) => (
              <li key={c.id}>
                <button
                  onClick={() => setSelected(c.id)}
                  aria-current={selected === c.id}
                  className={cx(
                    "w-full border-b border-line px-3 py-2 text-start hover:bg-hover",
                    selected === c.id && "bg-selected",
                  )}
                >
                  <div className="font-mono text-[13px]">{c.part_number}</div>
                  <div className="truncate text-xs text-text-3">{c.category}</div>
                </button>
              </li>
            ))}
          </ul>
        </Panel>
        <div className="min-h-0 overflow-y-auto">
          {!selected ? (
            <EmptyState icon={<BookOpen size={22} strokeWidth={1.5} />} title={t("components.select")} />
          ) : detail.isLoading || !detail.data ? (
            <LoadingState />
          ) : (
            <ComponentDetail record={detail.data} />
          )}
        </div>
      </div>
    </div>
  );
}
