import type { ReactNode } from "react";
import { AlertTriangle, Inbox } from "lucide-react";
import { Button } from "./Button";
import { cx } from "./cx";
import { Spinner } from "./Spinner";

export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
}: {
  icon?: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cx("flex flex-col items-center justify-center gap-2 px-6 py-10 text-center", className)}>
      <div className="text-text-3">{icon ?? <Inbox size={22} strokeWidth={1.5} />}</div>
      <p className="text-[13px] font-medium text-text">{title}</p>
      {description && <p className="max-w-md text-xs text-text-2">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ErrorState({
  title,
  message,
  onRetry,
  retryLabel = "Retry",
  className,
}: {
  title: ReactNode;
  message?: ReactNode;
  onRetry?: () => void;
  retryLabel?: string;
  className?: string;
}) {
  return (
    <div
      role="alert"
      className={cx("flex items-start gap-3 rounded-md border border-danger/40 bg-danger-soft p-3", className)}
    >
      <AlertTriangle size={16} className="mt-0.5 shrink-0 text-danger" />
      <div className="min-w-0 flex-1">
        <p className="text-[13px] font-medium text-text">{title}</p>
        {message && <p className="mt-0.5 break-words text-xs text-text-2">{message}</p>}
      </div>
      {onRetry && (
        <Button size="sm" onClick={onRetry}>
          {retryLabel}
        </Button>
      )}
    </div>
  );
}

export function LoadingState({ label = "Loading", className }: { label?: string; className?: string }) {
  return (
    <div role="status" className={cx("flex items-center justify-center gap-2 py-10 text-xs text-text-2", className)}>
      <Spinner size={14} />
      {label}
    </div>
  );
}

export function Callout({
  tone = "info",
  icon,
  title,
  children,
  className,
}: {
  tone?: "info" | "warn" | "danger" | "ok";
  icon?: ReactNode;
  title?: ReactNode;
  children?: ReactNode;
  className?: string;
}) {
  const tones = {
    info: "border-info/40 bg-info-soft",
    warn: "border-warn/40 bg-warn-soft",
    danger: "border-danger/40 bg-danger-soft",
    ok: "border-ok/40 bg-ok-soft",
  } as const;
  const iconTone = { info: "text-info", warn: "text-warn", danger: "text-danger", ok: "text-ok" } as const;
  return (
    <div className={cx("flex gap-2.5 rounded-md border px-3 py-2", tones[tone], className)}>
      {icon && <div className={cx("mt-0.5 shrink-0", iconTone[tone])}>{icon}</div>}
      <div className="min-w-0 text-xs text-text">
        {title && <p className="font-medium">{title}</p>}
        {children && <div className="text-text-2">{children}</div>}
      </div>
    </div>
  );
}
