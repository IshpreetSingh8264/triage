import { useEffect, useMemo, useState } from "react";
import { Activity, Archive, ArchiveRestore, BrainCircuit, Loader2, MessageSquare, Search, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import type { ErrorGroup, SessionItem } from "../lib/types";
import { notify, SeverityBadge } from "../components/ui";
import { shortDate, timeAgo } from "../lib/format";

const incidentTone = (status?: string | null) =>
  status === "open"
    ? "border-rose-400/30 text-rose-300"
    : status === "recovered"
      ? "border-sky-400/30 text-sky-300"
      : "border-emerald-400/30 text-emerald-300";

const groupTone = (status: string) =>
  status === "open"
    ? "border-rose-400/30 text-rose-300"
    : status === "recovered"
      ? "border-sky-400/30 text-sky-300"
      : "border-emerald-400/30 text-emerald-300";

export function HistoryPage({ onOpenSession }: { onOpenSession: (id: string) => void }) {
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [groups, setGroups] = useState<ErrorGroup[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [incidentStatus, setIncidentStatus] = useState("");
  const [service, setService] = useState("");
  const [severity, setSeverity] = useState("");
  const [days, setDays] = useState("0");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [systemBusy, setSystemBusy] = useState(false);

  async function load() {
    const [sessionRows, groupData] = await Promise.all([api.sessions(), api.groups()]);
    setSessions(sessionRows);
    setGroups(groupData.groups);
    setCounts(groupData.counts);
  }

  useEffect(() => {
    load().catch(() => undefined);
  }, []);

  const services = useMemo(() => [...new Set(sessions.map((session) => session.service).filter(Boolean))].sort(), [sessions]);
  const severities = useMemo(() => [...new Set(sessions.map((session) => session.severity).filter(Boolean))].sort(), [sessions]);

  const filtered = useMemo(() => {
    const cutoff = days === "0" ? 0 : Date.now() - Number(days) * 86400000;
    return sessions.filter(
      (session) =>
        (!status || session.status === status) &&
        (!incidentStatus || session.incident_status === incidentStatus) &&
        (!service || session.service === service) &&
        (!severity || session.severity === severity) &&
        (!cutoff || Date.parse(session.updated_at) >= cutoff) &&
        (!query ||
          session.title.toLowerCase().includes(query.toLowerCase()) ||
          session.id.includes(query) ||
          (session.service ?? "").includes(query.toLowerCase())),
    );
  }, [sessions, query, status, incidentStatus, service, severity, days]);

  function toggle(id: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  }

  function toggleAll() {
    setSelected((prev) => (prev.size === filtered.length ? new Set() : new Set(filtered.map((session) => session.id))));
  }

  async function toggleArchive(session: SessionItem) {
    await api.patchSession(session.id, { status: session.status === "archived" ? "active" : "archived" });
    await load();
  }

  async function remove(session: SessionItem) {
    if (!window.confirm(`Delete "${session.title}" and its messages?`)) return;
    await api.deleteSession(session.id);
    notify("Session deleted");
    await load();
  }

  async function bulkArchive() {
    await Promise.all([...selected].map((id) => api.patchSession(id, { status: "archived" })));
    notify(`${selected.size} session(s) archived`, "success");
    setSelected(new Set());
    await load();
  }

  async function bulkDelete() {
    if (!window.confirm(`Delete ${selected.size} session(s) and all their messages? This cannot be undone.`)) return;
    await Promise.all([...selected].map((id) => api.deleteSession(id)));
    notify(`${selected.size} session(s) deleted`, "success");
    setSelected(new Set());
    await load();
  }

  async function systemDiagnose() {
    setSystemBusy(true);
    try {
      const result = await api.systemInvestigate();
      if (result.started) {
        notify(`Investigating ${result.open_groups} open error group(s)`, "success");
        onOpenSession(result.session.id);
      } else {
        notify("No open error groups right now", "info");
      }
      await load();
    } catch (error) {
      notify(String(error), "error");
    } finally {
      setSystemBusy(false);
    }
  }

  async function resolveGroup(id: string) {
    await api.resolveGroup(id);
    await load();
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative">
          <Search size={13} className="absolute left-2.5 top-2.5 text-slate-500" />
          <input className="input w-56 pl-8" placeholder="Search sessions…" value={query} onChange={(event) => setQuery(event.target.value)} />
        </div>
        <select className="input w-32" value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">all status</option>
          <option value="active">active</option>
          <option value="archived">archived</option>
        </select>
        <select className="input w-32" value={incidentStatus} onChange={(event) => setIncidentStatus(event.target.value)}>
          <option value="">any incident</option>
          <option value="open">open</option>
          <option value="recovered">recovered</option>
          <option value="resolved">resolved</option>
        </select>
        <select className="input w-32" value={service} onChange={(event) => setService(event.target.value)}>
          <option value="">all services</option>
          {services.map((name) => (
            <option key={name} value={name!}>
              {name}
            </option>
          ))}
        </select>
        <select className="input w-32" value={severity} onChange={(event) => setSeverity(event.target.value)}>
          <option value="">all severity</option>
          {severities.map((name) => (
            <option key={name} value={name!}>
              {name}
            </option>
          ))}
        </select>
        <select className="input w-32" value={days} onChange={(event) => setDays(event.target.value)}>
          <option value="0">any date</option>
          <option value="1">last 24h</option>
          <option value="7">last 7 days</option>
          <option value="30">last 30 days</option>
        </select>
        <span className="chip ml-auto">{filtered.length} sessions</span>
        <button className="btn-primary px-2.5 py-1 text-[11px]" onClick={systemDiagnose} disabled={systemBusy}>
          {systemBusy ? <Loader2 size={12} className="animate-spin" /> : <BrainCircuit size={12} />}
          Diagnose whole system
        </button>
      </div>

      {selected.size > 0 && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-400/20 bg-emerald-400/[0.06] px-3 py-2 text-xs text-emerald-100">
          {selected.size} selected
          <div className="ml-auto flex gap-1.5">
            <button className="btn-ghost px-2 py-1 text-[11px]" onClick={bulkArchive}>
              <Archive size={12} /> Archive
            </button>
            <button className="btn-ghost border-rose-400/30 px-2 py-1 text-[11px] text-rose-300" onClick={bulkDelete}>
              <Trash2 size={12} /> Delete
            </button>
          </div>
        </div>
      )}

      <div className="card divide-y divide-white/5">
        <div className="flex items-center gap-3 px-4 py-2 text-[10px] uppercase tracking-wider text-slate-600">
          <input type="checkbox" className="accent-emerald-400" checked={filtered.length > 0 && selected.size === filtered.length} onChange={toggleAll} />
          <span>Session</span>
          <span className="ml-auto">Actions</span>
        </div>
        {filtered.map((session) => (
          <div key={session.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
            <input type="checkbox" className="accent-emerald-400" checked={selected.has(session.id)} onChange={() => toggle(session.id)} />
            <MessageSquare size={15} className={session.status === "archived" ? "text-slate-600" : "text-emerald-400"} />
            <button className="min-w-0 flex-1 text-left" onClick={() => onOpenSession(session.id)}>
              <div className="truncate text-xs font-medium text-slate-200">{session.title}</div>
              <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[10px] text-slate-600">
                <span>{session.id}</span>
                <span>updated {timeAgo(session.updated_at)}</span>
                <span>created {shortDate(session.created_at)}</span>
                {session.incident_resolved_at && <span>solved {shortDate(session.incident_resolved_at)}</span>}
              </div>
            </button>
            {session.service && <span className="chip font-mono">{session.service}</span>}
            {session.severity && <SeverityBadge severity={session.severity} />}
            {session.incident_status && <span className={`chip ${incidentTone(session.incident_status)}`}>{session.incident_status}</span>}
            <span className={`chip ${session.status === "archived" ? "text-slate-500" : "border-emerald-400/30 text-emerald-300"}`}>{session.status}</span>
            <div className="flex gap-1">
              <button className="btn-ghost px-2 py-1 text-[11px]" onClick={() => onOpenSession(session.id)}>
                Open
              </button>
              <button className="btn-ghost px-2 py-1" title="Archive / reopen" onClick={() => toggleArchive(session)}>
                {session.status === "archived" ? <ArchiveRestore size={13} /> : <Archive size={13} />}
              </button>
              <button className="btn-ghost border-rose-400/20 px-2 py-1 text-rose-300" onClick={() => remove(session)}>
                <Trash2 size={13} />
              </button>
            </div>
          </div>
        ))}
        {filtered.length === 0 && <div className="p-10 text-center text-xs text-slate-500">No sessions match. Open an incident to start one.</div>}
      </div>

      <div className="card p-4">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
            <Activity size={15} className="text-emerald-400" /> Error groups
          </h2>
          <span className="chip">{counts.open ?? 0} open</span>
          <span className="chip">{counts.recovered ?? 0} recovered</span>
          <span className="chip">{counts.resolved ?? 0} resolved</span>
          <span className="ml-auto text-[10px] text-slate-600">one row per error signature, not per log line</span>
        </div>
        <div className="divide-y divide-white/5">
          {groups.slice(0, 14).map((group) => (
            <div key={group.id} className="flex flex-wrap items-center gap-2 py-2 text-[11px]">
              <span className={`chip ${groupTone(group.status)}`}>{group.status}</span>
              <span className="font-mono text-slate-300">{group.service}</span>
              <span className="min-w-0 flex-1 truncate text-slate-500">{group.template}</span>
              <span className="text-slate-600">×{group.count}</span>
              <span className="text-slate-600">
                {group.resolved_at ? `solved ${shortDate(group.resolved_at)} · ${group.resolved_by}` : `last ${timeAgo(group.last_seen)}`}
              </span>
              {group.status !== "resolved" && (
                <button className="btn-ghost px-2 py-0.5 text-[10px]" onClick={() => resolveGroup(group.id)}>
                  Resolve
                </button>
              )}
            </div>
          ))}
          {groups.length === 0 && <div className="py-6 text-center text-[11px] text-slate-600">No error groups tracked yet.</div>}
        </div>
      </div>
    </div>
  );
}
