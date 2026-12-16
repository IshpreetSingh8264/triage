import { useEffect, useMemo, useState } from "react";
import { Activity, ArrowRight, Boxes, Radio, Sparkles, Zap } from "lucide-react";
import { api } from "../lib/api";
import { subscribe } from "../lib/ws";
import type { HealthMap, Incident, LogLine, Stats } from "../lib/types";
import { cn, Dot, SeverityBadge, Skeleton, Sparkline, Stat } from "../components/ui";
import { duration, timeAgo } from "../lib/format";

const scenarios: { label: string; service: string; mode: string; value?: number }[] = [
  { label: "Payments DB latency", service: "payments", mode: "db_latency", value: 3 },
  { label: "Inventory crash", service: "inventory", mode: "crash" },
  { label: "Bad deploy: payments", service: "payments", mode: "bad_deploy" },
  { label: "Gateway slow", service: "gateway", mode: "latency", value: 4 },
  { label: "Redis down", service: "inventory", mode: "db_down" },
];

const toneFor = (status?: string) =>
  status === "fault_injected"
    ? "orange"
    : status === "erroring"
      ? "rose"
      : status === "degraded"
        ? "amber"
        : status === "recovering"
          ? "sky"
          : "emerald";

export function Overview({
  onOpenIncident,
  onNavigate,
}: {
  onOpenIncident: (incidentId: string) => void;
  onNavigate: (tab: string) => void;
}) {
  const [health, setHealth] = useState<HealthMap>({});
  const [topology, setTopology] = useState<Record<string, string[]>>({});
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [faults, setFaults] = useState<Record<string, { mode: string; value?: number }>>({});
  const [logs, setLogs] = useState<LogLine[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");

  async function refresh() {
    try {
      const services = await api.services();
      setHealth(services.health);
      setTopology(services.topology);
      setIncidents(await api.incidents());
      setFaults(await api.faults());
      api.stats().then(setStats).catch(() => undefined);
    } catch {
      // backend may still be starting
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
    api.recentLogs({ limit: 800, minutes: 15 }).then(setLogs).catch(() => undefined);
    const timer = window.setInterval(refresh, 5000);
    const unsubscribe = subscribe((event) => {
      if (event.type === "log") setLogs((prev) => [...prev.slice(-700), event.line as LogLine]);
      if (event.type === "incident" || event.type === "faults" || event.type === "approval_decision") refresh();
    });
    return () => {
      window.clearInterval(timer);
      unsubscribe();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const errorSeries = useMemo(() => {
    const buckets = Array(12).fill(0) as number[];
    const now = Date.now();
    for (const line of logs) {
      if (line.level !== "ERROR") continue;
      const ms = Date.parse(line.ts);
      if (Number.isNaN(ms)) continue;
      const index = 11 - Math.floor((now - ms) / 60000);
      if (index >= 0 && index < 12) buckets[index] += 1;
    }
    return buckets;
  }, [logs]);

  const serviceSeries = useMemo(() => {
    const map: Record<string, number[]> = {};
    const now = Date.now();
    for (const line of logs) {
      if (line.level !== "ERROR") continue;
      const ms = Date.parse(line.ts);
      if (Number.isNaN(ms)) continue;
      const index = 11 - Math.floor((now - ms) / 60000);
      if (index < 0 || index > 11) continue;
      (map[line.service] ??= Array(12).fill(0))[index] += 1;
    }
    return map;
  }, [logs]);

  const errorCount5m = useMemo(() => {
    const cutoff = Date.now() - 5 * 60000;
    return logs.filter((line) => line.level === "ERROR" && Date.parse(line.ts) >= cutoff).length;
  }, [logs]);

  const openIncidents = incidents.filter((incident) => incident.status === "open");
  const services = Object.keys(topology).length ? Object.keys(topology) : Object.keys(health);
  const faulty = Object.keys(faults).length;

  async function inject(service: string, mode: string, value?: number) {
    setBusy(service + mode);
    try {
      await api.setFault(service, mode, value);
      await refresh();
    } finally {
      setBusy("");
    }
  }

  async function clearAll() {
    await Promise.all(Object.keys(faults).map((service) => api.clearFault(service)));
    await refresh();
  }

  async function resolveIncident(id: string) {
    await api.patchIncident(id, { status: "resolved" });
    await refresh();
  }

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Open incidents" value={openIncidents.length} hint={incidents.length ? `last: ${timeAgo(incidents[0]?.created_at)}` : "none yet"} tone={openIncidents.length ? "text-rose-300" : "text-slate-100"} />
        <Stat label="Injected faults" value={faulty} hint={faulty ? Object.keys(faults).join(", ") : "all clear"} tone={faulty ? "text-orange-300" : "text-emerald-300"} />
        <Stat label="Errors · 5 min" value={errorCount5m} hint="from live log stream" />
        <div className="card flex items-center justify-between px-4 py-3">
          <div>
            <div className="text-[11px] font-medium uppercase tracking-wider text-slate-500">Error rate · 12 min</div>
            <div className="mt-1 flex items-center gap-2 text-xs text-slate-400">
              <Radio size={12} className="text-emerald-400" /> live
            </div>
          </div>
          <Sparkline values={errorSeries} tone="#fb7185" />
        </div>
      </div>

      {stats?.last_diagnosis && (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-emerald-400/20 bg-emerald-400/[0.06] px-3 py-2 text-[11px] text-emerald-200">
          <Sparkles size={12} />
          last diagnosis: <b>{duration(stats.last_diagnosis.duration_ms)}</b> to compute
          {stats.last_diagnosis.time_since_failure_s != null && (
            <>
              · <b>{duration(stats.last_diagnosis.time_since_failure_s * 1000)}</b> after failure
            </>
          )}
          · root <span className="font-mono">{stats.last_diagnosis.root}</span>
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-[1.6fr_1fr]">
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
              <Activity size={15} className="text-emerald-400" /> Service health
            </h2>
            <button className="btn-ghost px-2 py-1 text-[11px]" onClick={() => onNavigate("topology")}>
              Open topology <ArrowRight size={12} />
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2.5 md:grid-cols-3">
            {loading && services.length === 0
              ? Array.from({ length: 6 }).map((_, index) => (
                  <div key={index} className="card p-3">
                    <Skeleton className="h-3 w-20" />
                    <Skeleton className="mt-2 h-2 w-full" />
                    <Skeleton className="mt-1 h-2 w-2/3" />
                  </div>
                ))
              : services.map((name) => {
              const data = health[name];
              const status = data?.status ?? "unknown";
              return (
                <button key={name} onClick={() => onNavigate("topology")} className="card group p-3 text-left transition hover:border-white/15">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-[13px] text-slate-200">{name}</span>
                    <Dot tone={toneFor(status)} pulse={status !== "healthy" && status !== "unknown"} />
                  </div>
                  <div className="mt-1 truncate text-[11px] text-slate-500">
                    {status.replace("_", " ")} · {Math.round((data?.error_rate ?? 0) * 100)}% err · p95 {Math.round(data?.p95_latency_ms ?? 0)}ms
                  </div>
                  <Sparkline values={serviceSeries[name] ?? Array(12).fill(0)} tone="#fb7185" className="mt-1 h-5 w-full opacity-70" />
                  {faults[name] && (
                    <div className="mt-1 inline-flex rounded border border-orange-400/30 bg-orange-500/10 px-1.5 py-0.5 font-mono text-[10px] text-orange-300">
                      {faults[name].mode}
                      {faults[name].value ? ` · ${faults[name].value}` : ""}
                    </div>
                  )}
                </button>
              );
            })}
          </div>

          <div className="card p-4">
            <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-200">
              <Zap size={15} className="text-amber-300" /> Demo controls
              <span className="ml-auto text-[10px] font-normal text-slate-500">break the system on purpose</span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {scenarios.map((scenario) => (
                <button
                  key={scenario.label}
                  className="btn-ghost px-2.5 py-1 text-[11px]"
                  disabled={busy !== ""}
                  onClick={() => inject(scenario.service, scenario.mode, scenario.value)}
                >
                  {scenario.label}
                </button>
              ))}
              <button className="btn-ghost border-rose-400/20 px-2.5 py-1 text-[11px] text-rose-300" onClick={clearAll}>
                Clear all
              </button>
            </div>
          </div>
        </section>

        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
              <Boxes size={15} className="text-sky-400" /> Incident feed
            </h2>
            <span className={cn("chip", openIncidents.length ? "border-rose-400/30 text-rose-300" : "text-slate-500")}>{openIncidents.length} open</span>
          </div>
          <div className="space-y-2">
            {incidents.slice(0, 7).map((incident) => (
              <div key={incident.id} className="card flex items-start justify-between gap-3 p-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <SeverityBadge severity={incident.severity} />
                    <span className="truncate font-mono text-[11px] text-slate-400">{incident.service}</span>
                    {incident.status !== "open" && (
                      <span className={`chip ${incident.status === "recovered" ? "border-sky-400/30 text-sky-300" : "text-slate-500"}`}>{incident.status}</span>
                    )}
                  </div>
                  <p className="mt-1 truncate text-xs text-slate-300">{incident.title}</p>
                  <p className="mt-0.5 text-[10px] text-slate-600">
                    ×{incident.count} · {timeAgo(incident.created_at)}
                  </p>
                </div>
                <div className="flex shrink-0 flex-col gap-1">
                  <button className="btn-ghost px-2 py-1 text-[11px]" onClick={() => onOpenIncident(incident.id)}>
                    Open
                  </button>
                  {incident.status === "open" && (
                    <button className="btn-ghost border-emerald-400/20 px-2 py-1 text-[11px] text-emerald-300" onClick={() => resolveIncident(incident.id)}>
                      Resolve
                    </button>
                  )}
                </div>
              </div>
            ))}
            {incidents.length === 0 && <div className="card px-4 py-10 text-center text-xs text-slate-500">No incidents yet. Break something with the demo controls.</div>}
          </div>
        </section>
      </div>
    </div>
  );
}
