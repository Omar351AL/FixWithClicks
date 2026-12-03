import type { KeyboardEvent, ReactNode } from "react";
import { cx } from "./cx";

export interface Column<T> {
  key: string;
  header: ReactNode;
  cell: (row: T) => ReactNode;
  className?: string;
  /** Right-align numeric columns. */
  numeric?: boolean;
  width?: string;
}

/**
 * Compact data table. Rows are keyboard-activatable when ``onRowClick`` is set
 * (Tab to a row, Enter or Space to open).
 */
export function DataTable<T>({
  columns,
  rows,
  rowKey,
  onRowClick,
  empty,
  className,
  caption,
  selectedKey,
}: {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  onRowClick?: (row: T) => void;
  empty?: ReactNode;
  className?: string;
  caption?: string;
  selectedKey?: string | null;
}) {
  if (rows.length === 0 && empty) return <>{empty}</>;
  const onKey = (e: KeyboardEvent, row: T) => {
    if (onRowClick && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      onRowClick(row);
    }
  };
  return (
    <div className={cx("overflow-auto", className)}>
      <table className="w-full border-collapse text-[13px]">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead className="sticky top-0 z-10 bg-surface">
          <tr>
            {columns.map((c) => (
              <th
                key={c.key}
                scope="col"
                style={c.width ? { width: c.width } : undefined}
                className={cx(
                  "h-8 border-b border-line px-3 text-start text-2xs font-semibold uppercase tracking-wide text-text-3",
                  c.numeric && "text-end",
                )}
              >
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const key = rowKey(row);
            return (
              <tr
                key={key}
                tabIndex={onRowClick ? 0 : undefined}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
                onKeyDown={(e) => onKey(e, row)}
                aria-selected={selectedKey === key || undefined}
                className={cx(
                  "border-b border-line last:border-b-0",
                  onRowClick && "cursor-pointer hover:bg-hover focus-visible:bg-hover",
                  selectedKey === key && "bg-selected",
                )}
              >
                {columns.map((c) => (
                  <td key={c.key} className={cx("h-9 px-3 align-middle", c.numeric && "text-end tabular", c.className)}>
                    {c.cell(row)}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
