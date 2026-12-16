import { ReactNode, useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";

export function cn(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

export function Dot({ tone = "emerald", pulse = false }: { tone?: string; pulse?: boolean }) {
  const map: Record<string, string> = {
    emerald: "bg-emerald-400",
    rose: "bg-rose-400",
    amber: "bg-amber-400",
    orange: "bg-orange-400",
    sky: "bg-sky-400",
    slate: "bg-slate-500",
  };
  return <span className={cn("inline-block h-2 w-2 rounded-full", map[tone] ?? map.slate, pulse && "animate-pulse-dot")} />;
}

export function Badge({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide", className)}>
      {children}
    </span>
  );
}

const severityTones: Record<string, string> = {
  critical: "border-rose-400/30 bg-rose-500/10 text-rose-300",
  high: "border-orange-400/30 bg-orange-500/10 text-orange-300",
  medium: "border-amber-400/30 bg-amber-500/10 text-amber-200",
  low: "border-sky-400/30 bg-sky-500/10 text-sky-300",
};

export function SeverityBadge({ severity }: { severity: string }) {
  return <Badge className={severityTones[severity] ?? severityTones.low}>{severity}</Badge>;
}

export function RiskBadge({ risk }: { risk: string }) {
  return <Badge className={severityTones[risk] ?? severityTones.medium}>risk · {risk}</Badge>;
}

export function Card({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("card", className)}>{children}</div>;
}

export function EmptyState({ icon, title, hint }: { icon?: ReactNode; title: string; hint?: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-white/10 px-6 py-12 text-center">
      {icon}
      <p className="text-sm font-medium text-slate-300">{title}</p>
      {hint && <p className="max-w-md text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export function Modal({
  open,
  onClose,
  title,
  children,
  wide = false,
}: {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  children: ReactNode;
  wide?: boolean;
}) {
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement as HTMLElement | null;
    const node = panelRef.current;
    const focusables = () =>
      Array.from(
        node?.querySelectorAll<HTMLElement>(
          'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
        ) ?? [],
      ).filter((element) => element.offsetParent !== null);
    focusables()[0]?.focus();

    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
        return;
      }
      if (event.key !== "Tab") return;
      const items = focusables();
      if (!items.length) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      previous?.focus?.();
    };
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/70 p-4 backdrop-blur-sm md:p-10" onMouseDown={onClose}>
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        className={cn("card animate-fade-up my-auto w-full border-white/10 bg-ink-800 p-5 shadow-2xl", wide ? "max-w-3xl" : "max-w-xl")}
        onMouseDown={(event) => event.stopPropagation()}
      >
        <div className="mb-4 flex items-start justify-between gap-4">
          <div className="text-base font-semibold text-slate-100">{title}</div>
          <button onClick={onClose} aria-label="Close dialog" className="rounded-md p-1 text-slate-400 hover:bg-white/5 hover:text-slate-200">
            <X size={16} />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

const DANGER_TOKEN =
  /(sudo|rm\s+-r[fF]|rm\s+-f[rR]|mkfs(?:\.\w+)?|of=\/dev\/\S+|chmod\s+-R\s+777|shutdown|reboot|halt|kill\s+-9\s+1|iptables\s+-F|userdel|\|\s*(?:sh|bash))/gi;

export function CommandPreview({ command, className }: { command: string; className?: string }) {
  const pieces: { text: string; danger: boolean }[] = [];
  let last = 0;
  let match: RegExpExecArray | null;
  DANGER_TOKEN.lastIndex = 0;
  while ((match = DANGER_TOKEN.exec(command || ""))) {
    if (match.index > last) pieces.push({ text: command.slice(last, match.index), danger: false });
    pieces.push({ text: match[0], danger: true });
    last = match.index + match[0].length;
  }
  if (last < (command || "").length) pieces.push({ text: command.slice(last), danger: false });

  return (
    <pre className={cn("overflow-x-auto rounded-lg border border-white/10 bg-black/40 p-3 font-mono text-xs text-emerald-200", className)}>
      {pieces.map((piece, index) =>
        piece.danger ? (
          <mark key={index} className="rounded bg-rose-500/25 px-0.5 text-rose-300">
            {piece.text}
          </mark>
        ) : (
          <span key={index}>{piece.text}</span>
        ),
      )}
    </pre>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-md bg-white/[0.06]", className)} />;
}

export function Sparkline({ values, className, tone = "#34d399" }: { values: number[]; className?: string; tone?: string }) {
  const width = 120;
  const height = 32;
  const max = Math.max(1, ...values);
  const points = values
    .map((value, index) => {
      const x = values.length <= 1 ? 0 : (index / (values.length - 1)) * width;
      const y = height - (value / max) * (height - 4) - 2;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  return (
    <svg viewBox={`0 0 ${width} ${height}`} className={cn("h-8 w-[120px]", className)} preserveAspectRatio="none">
      <polyline points={points} fill="none" stroke={tone} strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" opacity="0.9" />
    </svg>
  );
}

export function Stat({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: string; tone?: string }) {
  return (
    <div className="card px-4 py-3">
      <div className="text-[11px] font-medium uppercase tracking-wider text-slate-500">{label}</div>
      <div className={cn("mt-1 text-2xl font-semibold tabular-nums", tone ?? "text-slate-100")}>{value}</div>
      {hint && <div className="mt-0.5 text-xs text-slate-500">{hint}</div>}
    </div>
  );
}

export function JsonBlock({ value, label }: { value: unknown; label?: string }) {
  return (
    <details className="group rounded-lg border border-white/5 bg-black/20">
      <summary className="cursor-pointer select-none px-3 py-2 text-xs font-medium text-slate-400 group-open:text-slate-200">
        {label ?? "Raw data"}
      </summary>
      <pre className="max-h-80 overflow-auto border-t border-white/5 p-3 font-mono text-[11px] leading-relaxed text-slate-400">
        {JSON.stringify(value, null, 2)}
      </pre>
    </details>
  );
}

type ToastItem = { id: number; text: string; kind: "info" | "error" | "success" };
let toastListener: ((toast: ToastItem) => void) | null = null;

export function notify(text: string, kind: ToastItem["kind"] = "info") {
  toastListener?.({ id: Math.random(), text, kind });
}

export function Toaster() {
  const [items, setItems] = useState<ToastItem[]>([]);
  useEffect(() => {
    toastListener = (toast) => {
      setItems((prev) => [...prev, toast]);
      window.setTimeout(() => setItems((prev) => prev.filter((item) => item.id !== toast.id)), 4500);
    };
    return () => {
      toastListener = null;
    };
  }, []);

  return (
    <div className="pointer-events-none fixed bottom-5 right-5 z-[100] flex w-80 flex-col gap-2">
      {items.map((item) => (
        <div
          key={item.id}
          className={cn(
            "animate-fade-up pointer-events-auto flex items-start gap-2 rounded-lg border px-3 py-2 text-xs shadow-xl backdrop-blur",
            item.kind === "error"
              ? "border-rose-400/30 bg-rose-950/80 text-rose-200"
              : item.kind === "success"
                ? "border-emerald-400/30 bg-emerald-950/80 text-emerald-200"
                : "border-white/10 bg-ink-700/90 text-slate-200",
          )}
        >
          {item.kind === "error" ? <AlertTriangle size={14} /> : item.kind === "success" ? <CheckCircle2 size={14} /> : <Info size={14} />}
          <span className="leading-relaxed">{item.text}</span>
        </div>
      ))}
    </div>
  );
}
