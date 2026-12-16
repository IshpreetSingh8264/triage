import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  BrainCircuit,
  ChevronRight,
  Clock,
  Loader2,
  Send,
  Sparkles,
  Terminal,
  Wrench,
} from "lucide-react";
import { ApprovalModal } from "../components/ApprovalFlow";
import { AgentTimeline, Prose, TimelineMessage } from "../components/Timeline";
import { TopologyGraph } from "../components/TopologyGraph";
import { api } from "../lib/api";
import { subscribe } from "../lib/ws";
import type { Approval, Diagnosis, FixSuggestion, HealthMap, Incident, Message, SessionDetail } from "../lib/types";
import { cn, JsonBlock, notify, RiskBadge, SeverityBadge } from "../components/ui";
import { duration, pct, timeAgo } from "../lib/format";

function elapsed(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ${s % 60}s`;
  return `${Math.floor(m / 60)}h ${m % 60}m`;
}

const sideTabs = [
  { id: "root", label: "Root" },
  { id: "why", label: "Why?" },
  { id: "agent", label: "Agent" },
  { id: "evidence", label: "Evidence" },
  { id: "fixes", label: "Fixes" },
  { id: "runbooks", label: "Runbooks" },
];

const verdictTone: Record<string, string> = {
  "root candidate": "text-emerald-300",
  "cascade noise": "text-amber-300",
  contributor: "text-sky-300",
  "loud but not causal": "text-rose-300",
};

export function SessionPage({
  sessionId,
  onBack,
  onOpenTrace,
}: {
  sessionId: string;
  onBack: () => void;
  onOpenTrace?: (traceId: string) => void;
}) {
  const [detail, setDetail] = useState<SessionDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState({ diagnosis: false, agent: false });
  const [tab, setTab] = useState("root");
  const [approval, setApproval] = useState<Approval | null>(null);
  const [classification, setClassification] = useState<Approval["classification"]>();
  const [text, setText] = useState("");
  const [streamText, setStreamText] = useState("");
  const [tick, setTick] = useState(0);
  const [health, setHealth] = useState<HealthMap>({});
  const [topology, setTopology] = useState<Record<string, string[]>>({});
  const bottom = useRef<HTMLDivElement>(null);

  async function load() {
    try {
      setError(null);
      setDetail(await api.session(sessionId));
    } catch (err) {
      setError(String(err));
    }
  }

  useEffect(() => {
    setDetail(null);
    load();
    api.services()
      .then((data) => {
        setHealth(data.health);
        setTopology(data.topology);
      })
      .catch(() => undefined);
    const timer = window.setInterval(() => setTick((value) => value + 1), 1000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId]);

  useEffect(() => {
    return subscribe((event) => {
      if (event.session_id !== sessionId) return;
      if (event.type === "message") {
        const message = event.message as Message;
        if (message.kind === "investigation") setStreamText("");
        setDetail((prev) => {
          if (!prev) return prev;
          if (prev.messages.some((item) => item.id === message.id)) return prev;
          return { ...prev, messages: [...prev.messages, message] };
        });
      }
      if (event.type === "token") {
        setStreamText((prev) => prev + event.text);
      }
      if (event.type === "diagnosis") {
        setRunning((prev) => ({ ...prev, diagnosis: event.status === "running" }));
        if (event.status === "done" || event.status === "error") load();
      }
      if (event.type === "agent") {
        if (event.status === "running") setStreamText("");
        setRunning((prev) => ({ ...prev, agent: event.status === "running" }));
        if (event.status === "done" || event.status === "error") {
          setStreamText("");
          load();
        }
      }
      if (event.type === "approval_decision") {
        const decided = event.approval as Approval;
        setDetail((prev) =>
          prev
            ? {
                ...prev,
                messages: prev.messages.map((item) =>
                  item.kind === "approval" && item.data?.id === decided.id ? { ...item, data: { ...item.data, ...decided } } : item,
                ),
              }
            : prev,
        );
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId]);

  const messages = detail?.messages ?? [];

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, streamText.length]);

  const incident = useMemo<Incident | null>(() => messages.find((item) => item.kind === "incident")?.data ?? null, [messages]);

  const diagnosis = useMemo<Diagnosis | undefined>(() => {
    for (let index = messages.length - 1; index >= 0; index -= 1) {
      if (messages[index].kind === "diagnosis") return messages[index].data as Diagnosis;
    }
    return undefined;
  }, [messages]);

  const evidence = useMemo<Record<string, unknown> | undefined>(() => {
    for (let index = messages.length - 1; index >= 0; index -= 1) {
      if (messages[index].kind === "evidence") return messages[index].data;
    }
    return undefined;
  }, [messages]);

  const runbooks = (evidence?.runbook_matches as { name: string; text: string; score: number }[]) ?? [];

  async function diagnose() {
    await api.diagnose(sessionId);
    setRunning((prev) => ({ ...prev, diagnosis: true }));
  }

  async function investigate() {
    await api.investigate(sessionId);
    setRunning((prev) => ({ ...prev, agent: true }));
  }

  async function sendAndMaybeInvestigate(investigateAfter: boolean) {
    if (!text.trim()) return;
    const result = await api.postMessage(sessionId, text.trim(), investigateAfter);
    setText("");
    if (result.investigation === "started") setRunning((prev) => ({ ...prev, agent: true }));
    if (result.investigation === "queued") notify("Agent is running; your message is queued.", "info");
  }

  async function proposeFix(fix: FixSuggestion) {
    await api.proposeFix(sessionId, { ...fix, target_service: fix.target_service || diagnosis?.root_cause_service });
    notify("Fix proposed. Review and approve it in the timeline.", "success");
  }

  function reviewApproval(item: Approval, cls?: Approval["classification"]) {
    setApproval(item);
    setClassification(cls);
  }

  const timeSinceFailure = incident?.first_seen ? Date.now() / 1000 - incident.first_seen : null;
  const busy = running.diagnosis || running.agent;

  if (error) {
    return (
      <div className="card p-10 text-center">
        <div className="font-mono text-3xl text-slate-600">404</div>
        <p className="mt-2 text-xs text-slate-500">This session could not be loaded: {error.slice(0, 140)}</p>
        <button className="btn-ghost mt-3" onClick={onBack}>
          Back to history
        </button>
      </div>
    );
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4 xl:flex-row">
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <button className="btn-ghost px-2 py-1" onClick={onBack} aria-label="Back to history">
            <ArrowLeft size={14} />
          </button>
          <div className="min-w-0">
            <h1 className="truncate text-sm font-semibold text-slate-100">{detail?.session.title ?? "Loading session…"}</h1>
            <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
              {incident && (
                <>
                  <SeverityBadge severity={incident.severity} />
                  <span className="font-mono">{incident.service}</span>
                  <span>×{incident.count}</span>
                  <span>· opened {timeAgo(incident.created_at)}</span>
                </>
              )}
              {timeSinceFailure != null && (
                <span className="inline-flex items-center gap-1 rounded-md border border-rose-400/20 bg-rose-500/10 px-1.5 py-0.5 font-mono text-rose-300" title="Time since the failure was first observed">
                  <Clock size={10} /> T+{elapsed(timeSinceFailure)}
                </span>
              )}
              {diagnosis?.duration_ms != null && (
                <span className="inline-flex items-center gap-1 rounded-md border border-emerald-400/20 bg-emerald-500/10 px-1.5 py-0.5 font-mono text-emerald-300">
                  <Sparkles size={10} /> diagnosed in {duration(diagnosis.duration_ms)}
                </span>
              )}
            </div>
          </div>
          <div className="ml-auto flex gap-2">
            <button className="btn-ghost" onClick={diagnose} disabled={busy}>
              {running.diagnosis ? <Loader2 size={14} className="animate-spin" /> : <BrainCircuit size={14} />}
              Diagnose
            </button>
            <button className="btn-primary" onClick={investigate} disabled={busy}>
              {running.agent ? <Loader2 size={14} className="animate-spin" /> : <Wrench size={14} />}
              Investigate
            </button>
          </div>
        </div>

        <div className="min-h-0 flex-1 space-y-2.5 overflow-y-auto pr-1">
          {messages.map((message) => (
            <TimelineMessage key={message.id} message={message} onProposeFix={proposeFix} onReviewApproval={reviewApproval} onOpenTrace={onOpenTrace} />
          ))}
          {streamText && (
            <div className="card border-sky-400/20 p-4">
              <div className="mb-2 flex items-center gap-2 text-[11px] uppercase tracking-wider text-slate-500">
                <Loader2 size={12} className="animate-spin text-sky-300" /> streaming from the agent…
              </div>
              <Prose text={streamText} />
            </div>
          )}
          {busy && !streamText && (
            <div className="flex items-center gap-2 rounded-xl border border-white/5 bg-white/[0.02] px-3 py-2.5 text-xs text-slate-400">
              <Loader2 size={13} className="animate-spin text-emerald-400" />
              {running.diagnosis ? "Correlating traces and building evidence…" : "Investigating with tools…"}
            </div>
          )}
          {!detail && <div className="p-10 text-center text-xs text-slate-500">Loading…</div>}
          <div ref={bottom} />
        </div>

        <div className="mt-3 shrink-0 rounded-xl border border-white/10 bg-ink-800/90 p-2 backdrop-blur">
          <textarea
            className="h-16 w-full resize-none bg-transparent px-2 py-1 text-sm text-slate-200 placeholder:text-slate-500 focus:outline-none"
            placeholder="Add context for the investigation (deploy time, config change, what you saw)…"
            value={text}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                sendAndMaybeInvestigate(true);
              }
            }}
          />
          <div className="flex items-center justify-between px-1 pb-1">
            <span className="text-[10px] text-slate-600">
              {running.agent ? "agent running · new messages are queued" : "Enter sends · Shift+Enter newline"}
            </span>
            <div className="flex gap-1.5">
              <button className="btn-ghost px-2 py-1 text-[11px]" onClick={() => sendAndMaybeInvestigate(false)} disabled={!text.trim()} title="Store the message without starting the agent">
                Note only
              </button>
              <button className="btn-primary px-2 py-1 text-[11px]" onClick={() => sendAndMaybeInvestigate(true)} disabled={!text.trim()}>
                {running.agent ? <Loader2 size={12} className="animate-spin" /> : <Wrench size={12} />} Send
              </button>
            </div>
          </div>
        </div>
      </div>

      <aside className="hidden w-[400px] shrink-0 flex-col xl:flex">
        <div className="card flex min-h-0 flex-1 flex-col">
          <div className="flex gap-1 border-b border-white/5 p-1.5">
            {sideTabs.map((item) => (
              <button
                key={item.id}
                onClick={() => setTab(item.id)}
                className={cn(
                  "flex-1 rounded-md px-1.5 py-1.5 text-[11px] font-medium transition",
                  tab === item.id ? "bg-white/[0.07] text-slate-100" : "text-slate-500 hover:text-slate-300",
                )}
              >
                {item.label}
              </button>
            ))}
          </div>

          <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-3.5">
            {tab === "root" &&
              (diagnosis ? (
                <>
                  <div>
                    <div className="text-[10px] uppercase tracking-wider text-slate-500">Root cause</div>
                    {diagnosis.root_cause_service === "unknown" ? (
                      <div className="text-sm font-semibold text-amber-300">No clear root cause yet</div>
                    ) : (
                      <div className="font-mono text-base font-semibold text-emerald-300">{diagnosis.root_cause_service}</div>
                    )}
                    <div className="mt-1 flex items-center gap-2 text-[11px] text-slate-500">
                      <span className="chip">{Math.round(diagnosis.confidence * 100)}% confidence</span>
                      <span className="chip">{diagnosis.source}</span>
                    </div>
                  </div>
                  <p className="text-xs leading-relaxed text-slate-400">{diagnosis.summary}</p>
                  <div className="flex flex-wrap gap-1">
                    {(diagnosis.blast_radius?.all_impacted ?? []).map((service, index) => (
                      <span key={service} className={cn("chip font-mono", index === 0 && "border-rose-400/40 text-rose-200")}>
                        {service}
                      </span>
                    ))}
                  </div>
                  <TopologyGraph topology={topology} health={health} highlight={diagnosis.blast_radius?.affected_services ?? []} selected={diagnosis.root_cause_service} />
                  <JsonBlock value={diagnosis.evidence} label="Evidence bullets" />
                </>
              ) : (
                <Hint icon={<BrainCircuit size={18} />} text="Run Diagnose to see the root cause here." />
              ))}

            {tab === "why" &&
              (diagnosis ? (
                <>
                  <div className="grid grid-cols-2 gap-2">
                    <div className="rounded-lg border border-rose-400/20 bg-rose-500/[0.06] p-2.5">
                      <div className="text-[10px] uppercase tracking-wider text-rose-300/70">Loudest</div>
                      <div className="font-mono text-sm text-rose-200">{diagnosis.loudest?.service ?? "—"}</div>
                      <div className="text-[10px] text-slate-500">{diagnosis.loudest?.error_lines ?? 0} error lines</div>
                    </div>
                    <div className="rounded-lg border border-emerald-400/20 bg-emerald-500/[0.06] p-2.5">
                      <div className="text-[10px] uppercase tracking-wider text-emerald-300/70">Root cause</div>
                      <div className="font-mono text-sm text-emerald-200">{diagnosis.root_cause_service}</div>
                      <div className="text-[10px] text-slate-500">{pct(diagnosis.confidence)} confidence</div>
                    </div>
                  </div>

                  {diagnosis.confidence_factors && (
                    <div>
                      <div className="mb-1 text-[10px] uppercase tracking-wider text-slate-500">Confidence factors</div>
                      {Object.entries(diagnosis.confidence_factors).map(([name, value]) => (
                        <div key={name} className="mb-1.5">
                          <div className="flex justify-between text-[10px] text-slate-400">
                            <span>{name.replace(/_/g, " ")}</span>
                            <span>{pct(value)}</span>
                          </div>
                          <div className="h-1 overflow-hidden rounded bg-white/10">
                            <div className="h-full rounded bg-emerald-400/70" style={{ width: `${Math.min(100, value * 100)}%` }} />
                          </div>
                        </div>
                      ))}
                      <div className="text-[10px] leading-relaxed text-slate-600">{diagnosis.confidence_source}</div>
                    </div>
                  )}

                  <div>
                    <div className="mb-1 text-[10px] uppercase tracking-wider text-slate-500">Ranked differential</div>
                    <div className="space-y-2">
                      {(diagnosis.suspects ?? []).map((suspect) => (
                        <div
                          key={suspect.service}
                          className={cn(
                            "rounded-lg border p-2",
                            suspect.service === diagnosis.root_cause_service ? "border-emerald-400/30 bg-emerald-400/[0.05]" : "border-white/5",
                          )}
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-mono text-[11px] text-slate-200">{suspect.service}</span>
                            <span className={cn("text-[9px] uppercase tracking-wide", verdictTone[suspect.verdict] ?? "text-slate-500")}>{suspect.verdict}</span>
                          </div>
                          <div className="mt-1 flex items-center gap-2 text-[10px] text-slate-500">
                            <span>score {suspect.score.toFixed(2)}</span>
                            <span>self {Math.round(suspect.max_self_ms)}ms</span>
                            <span>{suspect.error_lines} err</span>
                          </div>
                          <div className="mt-1 h-1 overflow-hidden rounded bg-white/10">
                            <div className="h-full rounded bg-emerald-400/60" style={{ width: `${suspect.score * 100}%` }} />
                          </div>
                          <ul className="mt-1 space-y-0.5">
                            {suspect.reasons.map((reason, index) => (
                              <li key={index} className={cn("text-[10px] leading-snug", reason.startsWith("rejected") ? "text-rose-300/60" : "text-slate-500")}>
                                {reason}
                              </li>
                            ))}
                          </ul>
                        </div>
                      ))}
                    </div>
                  </div>
                </>
              ) : (
                <Hint icon={<BrainCircuit size={18} />} text="Run Diagnose to compare the loudest service with the actual root cause." />
              ))}

            {tab === "agent" && (
              <>
                <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-slate-500">
                  <span>Tool timeline</span>
                  {running.agent && <Loader2 size={11} className="animate-spin text-sky-300" />}
                </div>
                <AgentTimeline messages={messages} />
              </>
            )}

            {tab === "evidence" &&
              (evidence ? (
                <>
                  <div>
                    <div className="mb-1 text-[10px] uppercase tracking-wider text-slate-500">Suspect ranking</div>
                    {((evidence.suspects as { service: string; score: number }[]) ?? []).map((suspect) => (
                      <div key={suspect.service} className="mb-1.5">
                        <div className="flex items-center justify-between text-[11px]">
                          <span className="font-mono text-slate-300">{suspect.service}</span>
                          <span className="text-slate-500">{suspect.score.toFixed(2)}</span>
                        </div>
                        <div className="h-1 overflow-hidden rounded-full bg-white/10">
                          <div className="h-full rounded-full bg-emerald-400/70" style={{ width: `${suspect.score * 100}%` }} />
                        </div>
                      </div>
                    ))}
                  </div>
                  <JsonBlock value={evidence} label="Full evidence pack" />
                </>
              ) : (
                <Hint icon={<Terminal size={18} />} text="No evidence yet. Run Diagnose first." />
              ))}

            {tab === "fixes" &&
              (diagnosis?.fixes?.length ? (
                <div className="space-y-2">
                  {diagnosis.fixes.map((fix, index) => (
                    <div key={index} className="rounded-lg border border-white/5 bg-white/[0.02] p-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-medium text-slate-200">{fix.title}</span>
                        {fix.risk && <RiskBadge risk={fix.risk} />}
                      </div>
                      <pre className="mt-1 overflow-x-auto font-mono text-[10px] text-emerald-200/90">{fix.command}</pre>
                      <button className="btn-ghost mt-1.5 w-full px-2 py-0.5 text-[11px]" onClick={() => proposeFix(fix)}>
                        Propose for approval
                      </button>
                    </div>
                  ))}
                </div>
              ) : (
                <Hint icon={<Wrench size={18} />} text="Fixes appear after a diagnosis." />
              ))}

            {tab === "runbooks" &&
              (runbooks.length ? (
                <div className="space-y-2">
                  {runbooks.map((runbook) => (
                    <div key={runbook.name} className="rounded-lg border border-white/5 bg-white/[0.02] p-2.5">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-medium text-slate-200">{runbook.name}</span>
                        <span className="text-[10px] text-slate-500">{runbook.score.toFixed(2)}</span>
                      </div>
                      <p className="mt-1 line-clamp-6 text-[11px] leading-relaxed text-slate-500">{runbook.text}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <Hint icon={<ChevronRight size={18} />} text="Upload runbooks in Docs, then run Diagnose." />
              ))}
          </div>
        </div>
      </aside>

      <ApprovalModal approval={approval} classification={classification} onClose={() => setApproval(null)} onDecided={load} />
    </div>
  );
}

function Hint({ icon, text }: { icon: React.ReactNode; text: string }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-white/10 px-4 py-10 text-center text-xs text-slate-500">
      {icon}
      {text}
    </div>
  );
}
