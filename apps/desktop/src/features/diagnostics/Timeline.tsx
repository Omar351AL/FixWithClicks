import { Bot, Cpu, Gauge, User } from "lucide-react";
import { useEffect, useRef } from "react";
import { cx } from "@/design-system";
import type { SessionEvent } from "@/types/api";
import { formatTime } from "@/utilities/format";

const ACTOR_ICON = {
  model: Bot,
  technician: User,
  instrument: Gauge,
  system: Cpu,
} as const;

const ACTOR_TONE = {
  model: "text-accent",
  technician: "text-info",
  instrument: "text-warn",
  system: "text-text-3",
} as const;

function eventTone(type: string): string {
  if (type.endsWith("rejected") || type === "model.error") return "text-danger";
  if (type === "diagnosis.submitted") return "text-text font-medium";
  return "text-text";
}

/** Chronological event log. New events scroll into view unless the user scrolled up. */
export function Timeline({ events }: { events: SessionEvent[] }) {
  const ref = useRef<HTMLOListElement>(null);
  const stick = useRef(true);
  useEffect(() => {
    const el = ref.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  }, [events.length]);
  return (
    <ol
      ref={ref}
      aria-label="Session timeline"
      onScroll={(e) => {
        const el = e.currentTarget;
        stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
      }}
      className="h-full overflow-y-auto px-3 py-2"
    >
      {events.map((e) => {
        const Icon = ACTOR_ICON[e.actor] ?? Cpu;
        return (
          <li key={e.sequence} className="relative flex gap-2.5 pb-3 last:pb-0">
            <span className="absolute start-[9px] top-5 bottom-0 w-px bg-line" aria-hidden />
            <span className={cx("relative z-10 mt-0.5 flex h-[19px] w-[19px] shrink-0 items-center justify-center rounded-full border border-line bg-surface", ACTOR_TONE[e.actor])}>
              <Icon size={11} />
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-mono text-2xs uppercase tracking-wide text-text-3">{e.event_type}</span>
                <span className="font-mono text-2xs text-text-3">{formatTime(e.occurred_at)}</span>
              </div>
              <p className={cx("break-words text-xs leading-snug", eventTone(e.event_type))}>{e.summary}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
