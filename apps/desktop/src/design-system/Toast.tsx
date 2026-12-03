import { CheckCircle2, Info, TriangleAlert, X } from "lucide-react";
import { create } from "zustand";
import { cx } from "./cx";

type ToastTone = "ok" | "info" | "danger";

interface ToastItem {
  id: number;
  tone: ToastTone;
  title: string;
  message?: string;
}

interface ToastStore {
  items: ToastItem[];
  push: (t: Omit<ToastItem, "id">) => void;
  dismiss: (id: number) => void;
}

let nextId = 1;

export const useToasts = create<ToastStore>((set) => ({
  items: [],
  push: (t) => {
    const id = nextId++;
    set((s) => ({ items: [...s.items.slice(-3), { ...t, id }] }));
    window.setTimeout(() => set((s) => ({ items: s.items.filter((i) => i.id !== id) })), t.tone === "danger" ? 8000 : 4000);
  },
  dismiss: (id) => set((s) => ({ items: s.items.filter((i) => i.id !== id) })),
}));

export const toast = {
  ok: (title: string, message?: string) => useToasts.getState().push({ tone: "ok", title, message }),
  info: (title: string, message?: string) => useToasts.getState().push({ tone: "info", title, message }),
  error: (title: string, message?: string) => useToasts.getState().push({ tone: "danger", title, message }),
};

const ICONS = { ok: CheckCircle2, info: Info, danger: TriangleAlert };
const TONES = { ok: "text-ok", info: "text-info", danger: "text-danger" };

export function Toaster() {
  const { items, dismiss } = useToasts();
  return (
    <div aria-live="polite" className="pointer-events-none fixed bottom-4 end-4 z-50 flex w-80 flex-col gap-2">
      {items.map((t) => {
        const Icon = ICONS[t.tone];
        return (
          <div
            key={t.id}
            role={t.tone === "danger" ? "alert" : "status"}
            className="pointer-events-auto flex gap-2.5 rounded-md border border-line-strong bg-raised p-3 shadow-2"
          >
            <Icon size={16} className={cx("mt-0.5 shrink-0", TONES[t.tone])} />
            <div className="min-w-0 flex-1">
              <p className="text-[13px] font-medium">{t.title}</p>
              {t.message && <p className="mt-0.5 break-words text-xs text-text-2">{t.message}</p>}
            </div>
            <button aria-label="Dismiss" onClick={() => dismiss(t.id)} className="text-text-3 hover:text-text">
              <X size={14} />
            </button>
          </div>
        );
      })}
    </div>
  );
}
