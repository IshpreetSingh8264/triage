export function timeAgo(input?: number | string | null): string {
  if (input == null) return "—";
  let ms: number;
  if (typeof input === "number") {
    ms = input > 1e12 ? input : input * 1000;
  } else {
    ms = Date.parse(input);
  }
  if (Number.isNaN(ms)) return "—";
  const diff = Math.max(0, Date.now() - ms);
  const seconds = Math.floor(diff / 1000);
  if (seconds < 60) return `${seconds}s ago`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

export function clock(iso?: string | null): string {
  if (!iso) return "—";
  const date = new Date(iso);
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function shortDate(iso?: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function pretty(value: unknown): string {
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

export function pct(value?: number | null): string {
  if (value == null) return "—";
  return `${Math.round(value * 100)}%`;
}

export function duration(ms?: number | null): string {
  if (ms == null) return "—";
  return ms < 1000 ? `${Math.round(ms)}ms` : `${(ms / 1000).toFixed(1)}s`;
}

export const severityClass: Record<string, string> = {
  critical: "border-rose-400/30 bg-rose-500/10 text-rose-300",
  high: "border-orange-400/30 bg-orange-500/10 text-orange-300",
  medium: "border-amber-400/30 bg-amber-500/10 text-amber-200",
  low: "border-sky-400/30 bg-sky-500/10 text-sky-300",
};

export const statusClass: Record<string, string> = {
  healthy: "text-emerald-300",
  erroring: "text-rose-300",
  degraded: "text-amber-300",
  fault_injected: "text-orange-300",
};
