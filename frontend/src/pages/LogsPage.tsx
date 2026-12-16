import { useEffect, useMemo, useRef, useState } from "react";
import { Pause, Play, Search, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import { subscribe } from "../lib/ws";
import type { LogLine, TraceResponse } from "../lib/types";
import { cn, Modal } from "../components/ui";
import { clock } from "../lib/format";

const ROW_H = 26;
const CAP = 10000;

const levelTone: Record<string, string> = {
  ERROR: "text-rose-300",
  WARNING: "text-amber-300",
  WARN: "text-amber-300",
  INFO: "text-slate-400",
};

function escapeRegExp(value: string) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function Highlight({ text, query }: { text: string; query: string }) {
  if (!query.trim()) return <>{text}</>;
  const parts = text.split(new RegExp(`(${escapeRegExp(query)})`, "ig"));
  return (
    <>
      {parts.map((part, index) =>
        part.toLowerCase() === query.toLowerCase() ? (
          <mark key={index} className="rounded bg-amber-400/30 px-0.5 text-amber-100">
            {part}
          </mark>
        ) : (
          <span key={index}>{part}</span>
        ),
      )}
    </>
  );
}

export function LogsPage({
  initialTraceId,
  onConsumed,
}: {
  initialTraceId?: string | null;
  onConsumed?: () => void;
}) {
  const [lines, setLines] = useState<LogLine[]>([]);
  const [paused, setPaused] = useState(false);
  const [service, setService] = useState("");
  const [level, setLevel] = useState("");
  const [query, setQuery] = useState("");
  const [follow, setFollow] = useState(true);
  const [scrollTop, setScrollTop] = useState(0);
  const [viewportH, setViewportH] = useState(600);
  const [trace, setTrace] = useState<TraceResponse | null>(null);
  const [traceLoading, setTraceLoading] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const pausedRef = useRef(paused);

  useEffect(() => {
    pausedRef.current = paused;
  }, [paused]);

  useEffect(() => {
    api.recentLogs({ limit: 500, minutes: 10 }).then(setLines).catch(() => undefined);
    const unsubscribe = subscribe((event) => {
      if (event.type !== "log" || pausedRef.current) return;
      setLines((prev) => [...prev.slice(-(CAP - 1)), event.line as LogLine]);
    });
    return unsubscribe;
  }, []);

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const observer = new ResizeObserver(() => setViewportH(element.clientHeight));
    observer.observe(element);
    setViewportH(element.clientHeight);
    return () => observer.disconnect();
  }, []);

  const services = useMemo(() => [...new Set(lines.map((line) => line.service))].sort(), [lines]);
  const filtered = useMemo(
    () =>
      lines.filter(
        (line) =>
          (!service || line.service === service) &&
          (!level || line.level === level) &&
          (!query || JSON.stringify(line).toLowerCase().includes(query.toLowerCase())),
      ),
    [lines, service, level, query],
  );

  useEffect(() => {
    if (follow && containerRef.current) containerRef.current.scrollTop = containerRef.current.scrollHeight;
  }, [filtered.length, follow]);

  const start = Math.max(0, Math.floor(scrollTop / ROW_H) - 8);
  const visibleCount = Math.ceil(viewportH / ROW_H) + 16;
  const end = Math.min(filtered.length, start + visibleCount);
  const visible = filtered.slice(start, end);

  async function openTrace(traceId?: string | null) {
    if (!traceId) return;
    setTraceLoading(true);
    try {
      setTrace(await api.trace(traceId));
    } finally {
      setTraceLoading(false);
    }
  }

  useEffect(() => {
    if (initialTraceId) {
      openTrace(initialTraceId);
      onConsumed?.();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialTraceId]);

  return (
    <div className="flex h-[calc(100vh-8.5rem)] flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative">
          <Search size={13} className="absolute left-2.5 top-2.5 text-slate-500" />
          <input className="input w-56 pl-8 md:w-64" placeholder="Search logs…" value={query} onChange={(event) => setQuery(event.target.value)} />
        </div>
        <select className="input w-32 md:w-36" value={service} onChange={(event) => setService(event.target.value)}>
          <option value="">all services</option>
          {services.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
        <select className="input w-28 md:w-32" value={level} onChange={(event) => setLevel(event.target.value)}>
          <option value="">all levels</option>
          <option>ERROR</option>
          <option>WARNING</option>
          <option>INFO</option>
        </select>
        <button className="btn-ghost" onClick={() => setPaused((value) => !value)}>
          {paused ? <Play size={13} /> : <Pause size={13} />} {paused ? "Resume" : "Pause"}
        </button>
        <button className={cn("btn-ghost", follow && "border-emerald-400/30 text-emerald-300")} onClick={() => setFollow((value) => !value)}>
          Follow
        </button>
        <button className="btn-ghost ml-auto" onClick={() => setLines([])}>
          <Trash2 size={13} /> Clear
        </button>
        <span className="chip">{filtered.length} lines</span>
        {paused && <span className="chip border-amber-400/30 text-amber-300">paused</span>}
      </div>

      <div ref={containerRef} className="card min-h-0 flex-1 overflow-auto p-0" onScroll={(event) => setScrollTop(event.currentTarget.scrollTop)}>
        <div style={{ height: filtered.length * ROW_H }} className="relative">
          <div style={{ transform: `translateY(${start * ROW_H}px)` }}>
            {visible.map((line, index) => (
              <div
                key={start + index}
                onClick={() => openTrace(line.trace_id)}
                className={cn(
                  "flex items-center gap-2 border-b border-white/[0.03] px-3 font-mono text-[11px] hover:bg-white/[0.03]",
                  line.trace_id && "cursor-pointer",
                )}
                style={{ height: ROW_H }}
                title={line.trace_id ? "Open trace" : undefined}
              >
                <span className="w-16 shrink-0 text-slate-600">{clock(line.ts)}</span>
                <span className={cn("w-14 shrink-0 font-semibold", levelTone[line.level] ?? "text-slate-500")}>{line.level}</span>
                <span className="w-20 shrink-0 truncate text-sky-300/80">{line.service}</span>
                <span className="min-w-0 flex-1 truncate text-slate-300">
                  <Highlight text={line.msg} query={query} />
                </span>
                <span className="w-14 shrink-0 text-right text-slate-600">{line.latency_ms != null ? `${Math.round(line.latency_ms)}ms` : ""}</span>
              </div>
            ))}
          </div>
        </div>
        {filtered.length === 0 && <div className="p-10 text-center text-xs text-slate-500">No log lines match.</div>}
      </div>

      <Modal open={!!trace || traceLoading} onClose={() => setTrace(null)} wide title={trace ? `Trace ${trace.trace_id}` : "Loading trace…"}>
        {traceLoading && <div className="p-6 text-center text-xs text-slate-500">Loading…</div>}
        {trace && (
          <div className="space-y-3">
            <div className="flex flex-wrap gap-1.5">
              {trace.services.map((name) => (
                <span key={name} className="chip font-mono">
                  {name}
                </span>
              ))}
              <span className="chip">{trace.lines.length} lines</span>
            </div>
            <div className="max-h-[60vh] overflow-auto rounded-lg border border-white/5 bg-black/25">
              {trace.lines.map((line, index) => (
                <div key={index} className="flex gap-2 border-b border-white/[0.03] px-3 py-1 font-mono text-[10px]">
                  <span className="w-16 shrink-0 text-slate-600">{clock(line.ts)}</span>
                  <span className={cn("w-12 shrink-0 font-semibold", levelTone[line.level] ?? "text-slate-500")}>{line.level}</span>
                  <span className="w-16 shrink-0 text-sky-300/70">{line.service}</span>
                  <span className="min-w-0 flex-1 text-slate-400">{line.msg}</span>
                  <span className="shrink-0 text-slate-600">{line.latency_ms != null ? `${Math.round(line.latency_ms)}ms` : ""}</span>
                </div>
              ))}
              {trace.lines.length === 0 && <div className="p-6 text-center text-xs text-slate-500">Trace is older than the retention window.</div>}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
