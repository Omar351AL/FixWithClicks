import type { HTMLAttributes, ReactNode } from "react";
import { cx } from "./cx";

/** Bordered section with an optional compact header. The basic layout unit. */
export function Panel({
  title,
  actions,
  subtitle,
  children,
  className,
  bodyClassName,
  flush,
  ...rest
}: Omit<HTMLAttributes<HTMLElement>, "title"> & {
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  bodyClassName?: string;
  /** Remove body padding (tables, lists). */
  flush?: boolean;
}) {
  return (
    <section className={cx("flex min-h-0 flex-col rounded-lg border border-line bg-surface", className)} {...rest}>
      {(title || actions) && (
        <header className="flex min-h-9 items-center justify-between gap-3 border-b border-line px-3 py-1.5">
          <div className="min-w-0">
            {title && <h2 className="truncate text-xs font-semibold uppercase tracking-wide text-text-2">{title}</h2>}
            {subtitle && <p className="truncate text-xs text-text-3">{subtitle}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-1.5">{actions}</div>}
        </header>
      )}
      <div className={cx("min-h-0 flex-1", !flush && "p-3", bodyClassName)}>{children}</div>
    </section>
  );
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="flex items-end justify-between gap-4 pb-3">
      <div className="min-w-0">
        <h1 className="text-lg font-semibold tracking-tight text-text">{title}</h1>
        {description && <p className="mt-0.5 text-[13px] text-text-2">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </div>
  );
}

export function KeyValueList({ items, className }: { items: [ReactNode, ReactNode][]; className?: string }) {
  return (
    <dl className={cx("grid grid-cols-[minmax(7rem,auto)_1fr] gap-x-4 gap-y-1.5 text-[13px]", className)}>
      {items.map(([k, v], i) => (
        <div key={i} className="contents">
          <dt className="text-text-3">{k}</dt>
          <dd className="min-w-0 break-words text-text">{v ?? <span className="text-text-3">-</span>}</dd>
        </div>
      ))}
    </dl>
  );
}
