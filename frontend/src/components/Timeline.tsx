import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  FileText,
  Terminal,
  Wrench,
  XCircle,
} from "lucide-react";
import { useState } from "react";
import { clock, duration, pretty, pct, timeAgo } from "../lib/format";
import type { Approval, Diagnosis, FixSuggestion, Message } from "../lib/types";
import { Markdown } from "./Markdown";
import {
  Badge,
  cn,
  CommandPreview,
  JsonBlock,
  RiskBadge,
  SeverityBadge,
} from "./ui";

export function Prose({ text }: { text: string }) {
  return <Markdown text={text} />;
}

function ConfidenceBar({ value }: { value: number }) {
  const tone = value >= 0.7 ? "bg-emerald-400" : value >= 0.4 ? "bg-amber-400" : "bg-rose-400";
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-28 overflow-hidden rounded-full bg-white/10">
        <div className={cn("h-full rounded-full", tone)} style={{ width: `${Math.round(value * 100)}%` }} />
      </div>
      <span className="text-[11px] tabular-nums text-slate-400">{pct(value)}</span>
    </div>
  );
}

function EvidenceBullet({
  text,
  citations,
  picked,
  onPick,
}: {
  text: string;
  citations: Record<string, { kind: string; label: string }>;
  picked: string | null;
  onPick: (id: string) => void;
}) {
  const parts = text.split(/(\[[a-z]+:[^\]\s]+\])/g);
  return (
    <li className="flex gap-2 text-xs text-slate-400">
      <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-emerald-400/70" />
      <span className="flex-1 leading-relaxed">
        {parts.map((part, index) => {
          const match = part.match(/^\[([a-z]+:[^\]\s]+)\]$/);
          if (!match) return <span key={index}>{part}</span>;
          const id = match[1];
          if (!citations[id]) {
            return (
              <span key={index} className="ml-1 font-mono text-[10px] text-slate-600">
                {part}
              </span>
            );
          }
          return (
            <button
              key={index}
              onClick={() => onPick(id)}
              className={cn(
                "ml-1 inline-flex items-center rounded border px-1 py-0.5 font-mono text-[10px] transition",
                picked === id
                  ? "border-emerald-400/50 bg-emerald-400/15 text-emerald-200"
                  : "border-white/10 bg-white/[0.04] text-slate-400 hover:border-emerald-400/30 hover:text-emerald-200",
              )}
            >
              {id}
            </button>
          );
        })}
      </span>
    </li>
  );
}

export function DiagnosisCard({
  diagnosis,
  onProposeFix,
  onOpenTrace,
}: {
  diagnosis: Diagnosis;
  onProposeFix: (fix: FixSuggestion) => void;
  onOpenTrace?: (traceId: string) => void;
}) {
  const [picked, setPicked] = useState<string | null>(null);
  const citations = diagnosis.citations ?? {};
  const pickedCitation = picked ? citations[picked] : null;
  const low = diagnosis.confidence < 0.55;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-500">Root cause</div>
          {diagnosis.root_cause_service === "unknown" ? (
            <div className="text-sm font-semibold text-amber-300">No clear root cause yet</div>
          ) : (
            <div className="font-mono text-lg font-semibold text-emerald-300">{diagnosis.root_cause_service}</div>
          )}
        </div>
        <div className="flex flex-col items-end gap-1">
          <ConfidenceBar value={diagnosis.confidence} />
          <div className="flex items-center gap-2 text-[11px] text-slate-500">
            <span className="chip">{diagnosis.source === "llm" ? "LLM-grounded" : "deterministic"}</span>
            {diagnosis.duration_ms != null && <span>{duration(diagnosis.duration_ms)} to diagnose</span>}
            {diagnosis.time_since_failure_s != null && <span>· {duration(diagnosis.time_since_failure_s * 1000)} after failure</span>}
          </div>
        </div>
      </div>

      {low && (
        <div className="flex items-start gap-2 rounded-lg border border-amber-400/25 bg-amber-500/[0.07] p-2.5 text-[11px] leading-relaxed text-amber-200">
          <AlertTriangle size={13} className="mt-0.5 shrink-0" />
          Low confidence ({pct(diagnosis.confidence)}). Add context (deploy time, config change, what you saw) and run Investigate to narrow it down.
        </div>
      )}

      <Prose text={diagnosis.summary} />

      {diagnosis.evidence?.length > 0 && (
        <div>
          <div className="mb-1 flex items-center justify-between text-[11px] font-medium uppercase tracking-wider text-slate-500">
            <span>Evidence · cited</span>
            {!!diagnosis.rejected_claims?.length && <span className="normal-case text-amber-300/70">{diagnosis.rejected_claims.length} uncited claim(s) rejected</span>}
          </div>
          <ul className="space-y-1">
            {diagnosis.evidence.map((item, index) => (
              <EvidenceBullet key={index} text={item} citations={citations} picked={picked} onPick={(id) => setPicked((current) => (current === id ? null : id))} />
            ))}
          </ul>
          {pickedCitation && (
            <div className="mt-2 rounded-lg border border-white/10 bg-black/25 p-2.5">
              <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-slate-500">
                <span>
                  {pickedCitation.kind} · {pickedCitation.label}
                </span>
                <button className="normal-case text-slate-500 hover:text-slate-300" onClick={() => setPicked(null)}>
                  close
                </button>
              </div>
              <pre className="mt-1 max-h-40 overflow-auto font-mono text-[10px] leading-relaxed text-slate-400">{pretty(pickedCitation.detail)}</pre>
              {pickedCitation.detail?.trace_id ? (
                <button className="btn-ghost mt-1.5 px-2 py-0.5 text-[10px]" onClick={() => onOpenTrace?.(String(pickedCitation.detail.trace_id))}>
                  Open trace in Live Logs
                </button>
              ) : null}
            </div>
          )}
        </div>
      )}

      {diagnosis.confidence_factors && (
        <div className="flex flex-wrap gap-1.5">
          {Object.entries(diagnosis.confidence_factors).map(([name, value]) => (
            <span key={name} className="chip">
              {name.replace(/_/g, " ")} · {pct(value)}
            </span>
          ))}
        </div>
      )}

      <div>
        <div className="mb-1 text-[11px] font-medium uppercase tracking-wider text-slate-500">Blast radius</div>
        <div className="flex flex-wrap items-center gap-1.5">
          {(diagnosis.blast_radius?.all_impacted ?? []).map((service, index) => (
            <span key={service} className={cn("chip", index === 0 && "border-rose-400/40 bg-rose-500/10 text-rose-200")}>
              {service}
            </span>
          ))}
          {diagnosis.blast_radius?.affected_users_pct != null && <span className="chip">~{diagnosis.blast_radius.affected_users_pct}% of traffic</span>}
        </div>
        {diagnosis.blast_radius?.explanation && <p className="mt-1.5 text-xs text-slate-400">{diagnosis.blast_radius.explanation}</p>}
      </div>

      {diagnosis.fixes?.length > 0 && (
        <div>
          <div className="mb-1 text-[11px] font-medium uppercase tracking-wider text-slate-500">Suggested fixes</div>
          <div className="space-y-2">
            {diagnosis.fixes.map((fix, index) => (
              <div key={index} className="rounded-lg border border-white/5 bg-white/[0.02] p-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-medium text-slate-200">{fix.title}</span>
                    {fix.risk && <RiskBadge risk={fix.risk} />}
                    {fix.requires_sudo && <Badge className="border-amber-400/30 bg-amber-500/10 text-amber-300">sudo</Badge>}
                  </div>
                  <button className="btn-ghost px-2 py-0.5 text-[11px]" onClick={() => onProposeFix(fix)}>
                    Propose
                  </button>
                </div>
                <CommandPreview command={fix.command} className="mt-1.5 border-0 bg-transparent p-0 text-[11px]" />
                {fix.why && <p className="mt-1 text-[11px] text-slate-500">{fix.why}</p>}
              </div>
            ))}
          </div>
        </div>
      )}

      {diagnosis.caveats && diagnosis.caveats.length > 0 && (
        <div className="rounded-lg border border-amber-400/20 bg-amber-500/[0.06] p-2.5 text-[11px] text-amber-200/80">
          <span className="font-semibold uppercase tracking-wide">Caveats</span>
          <ul className="mt-1 list-inside list-disc">
            {diagnosis.caveats.map((caveat, index) => (
              <li key={index}>{caveat}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export function EvidenceCard({ data }: { data: Record<string, unknown> }) {
  const suspects = (data.suspects as { service: string; score: number }[]) ?? [];
  const traces = data.trace_analysis as { error_traces?: number; trace_count?: number } | undefined;
  const runbooks = (data.runbook_matches as { name: string; score: number }[]) ?? [];
  return (
    <details className="group rounded-xl border border-white/5 bg-white/[0.02]">
      <summary className="flex cursor-pointer select-none items-center gap-2 px-3 py-2 text-xs text-slate-400 group-open:text-slate-200">
        <ChevronDown size={13} className="transition group-open:rotate-180" />
        Evidence pack
        <span className="text-slate-600">·</span>
        <span>{traces?.error_traces ?? 0} failing traces of {traces?.trace_count ?? 0}</span>
        {runbooks.length > 0 && <span className="text-slate-600">· {runbooks.length} runbook matches</span>}
      </summary>
      <div className="space-y-3 border-t border-white/5 p-3">
        <div className="grid gap-1.5">
          {suspects.map((suspect) => (
            <div key={suspect.service} className="flex items-center gap-2">
              <span className="w-24 truncate font-mono text-[11px] text-slate-300">{suspect.service}</span>
              <div className="h-1 flex-1 overflow-hidden rounded-full bg-white/10">
                <div className="h-full rounded-full bg-emerald-400/70" style={{ width: `${Math.round(suspect.score * 100)}%` }} />
              </div>
              <span className="w-10 text-right text-[10px] tabular-nums text-slate-500">{suspect.score.toFixed(2)}</span>
            </div>
          ))}
        </div>
        {runbooks.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {runbooks.map((runbook) => (
              <span key={runbook.name} className="chip">
                <FileText size={10} /> {runbook.name}
              </span>
            ))}
          </div>
        )}
        <JsonBlock value={data} label="Full evidence JSON" />
      </div>
    </details>
  );
}

export function ApprovalCard({ approval, onReview }: { approval: Approval; onReview: (approval: Approval) => void }) {
  const executed = approval.status === "executed";
  const denied = approval.status === "denied";
  return (
    <div className={cn("rounded-xl border p-3", executed ? "border-emerald-400/20 bg-emerald-500/[0.05]" : denied ? "border-rose-400/20 bg-rose-500/[0.05]" : "border-white/10 bg-white/[0.02]")}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-slate-200">{approval.title}</span>
          <RiskBadge risk={approval.risk} />
          {approval.requires_sudo && <Badge className="border-amber-400/30 bg-amber-500/10 text-amber-300">sudo</Badge>}
          <Badge className={executed ? "border-emerald-400/30 bg-emerald-500/10 text-emerald-300" : denied ? "border-rose-400/30 bg-rose-500/10 text-rose-300" : "border-sky-400/30 bg-sky-500/10 text-sky-300"}>
            {approval.status}
          </Badge>
        </div>
        {approval.status === "pending" && (
          <button className="btn-primary px-2.5 py-1 text-[11px]" onClick={() => onReview(approval)}>
            Review & decide
          </button>
        )}
      </div>
      <CommandPreview command={approval.command} className="mt-2 border-0 bg-black/20 p-2 text-[11px]" />
      {approval.result && <pre className="mt-2 whitespace-pre-wrap border-t border-white/5 pt-2 font-mono text-[10px] text-slate-400">{approval.result}</pre>}
    </div>
  );
}

export function ToolCard({ message }: { message: Message }) {
  const [open, setOpen] = useState(false);
  const data = message.data ?? {};
  return (
    <div className="rounded-lg border border-white/5 bg-black/20">
      <button className="flex w-full items-center gap-2 px-3 py-2 text-left" onClick={() => setOpen((value) => !value)}>
        <Wrench size={12} className="text-sky-300" />
        <span className="font-mono text-[11px] text-sky-200">{data.tool}</span>
        <span className="truncate font-mono text-[10px] text-slate-600">{JSON.stringify(data.args)}</span>
        <ChevronDown size={12} className={cn("ml-auto text-slate-500 transition", open && "rotate-180")} />
      </button>
      {open && (
        <pre className="max-h-64 overflow-auto border-t border-white/5 p-3 font-mono text-[10px] leading-relaxed text-slate-400">{pretty(data.result)}</pre>
      )}
    </div>
  );
}

export function AgentTimeline({ messages }: { messages: Message[] }) {
  const steps = messages.filter((message) => message.kind === "tool");
  if (!steps.length) return <p className="text-xs leading-relaxed text-slate-500">No agent steps yet. Click Investigate to run the bounded tool loop.</p>;
  return (
    <ol className="relative ml-1 space-y-3 border-l border-white/10 pl-4">
      {steps.map((message, index) => (
        <li key={message.id} className="relative">
          <span className="absolute -left-[22px] top-1 h-2.5 w-2.5 rounded-full bg-sky-400/80 ring-4 ring-ink-800" />
          <div className="font-mono text-[11px] text-sky-200">
            {index + 1}. {message.data?.tool}
          </div>
          <div className="truncate font-mono text-[10px] text-slate-600">{JSON.stringify(message.data?.args)}</div>
          <details className="mt-1">
            <summary className="cursor-pointer text-[10px] text-slate-500 hover:text-slate-300">result</summary>
            <pre className="mt-1 max-h-44 overflow-auto rounded bg-black/30 p-2 font-mono text-[10px] leading-relaxed text-slate-400">{pretty(message.data?.result)}</pre>
          </details>
        </li>
      ))}
    </ol>
  );
}

export function TimelineMessage({
  message,
  onProposeFix,
  onReviewApproval,
  onOpenTrace,
}: {
  message: Message;
  onProposeFix: (fix: FixSuggestion) => void;
  onReviewApproval: (approval: Approval) => void;
  onOpenTrace?: (traceId: string) => void;
}) {
  const data = message.data ?? {};

  if (message.kind === "tool") return <ToolCard message={message} />;

  if (message.kind === "evidence") return <EvidenceCard data={data} />;

  if (message.kind === "diagnosis") {
    return (
      <div className="card border-emerald-400/10 p-4">
        <DiagnosisCard diagnosis={data as Diagnosis} onProposeFix={onProposeFix} onOpenTrace={onOpenTrace} />
      </div>
    );
  }

  if (message.kind === "approval") return <ApprovalCard approval={data as Approval} onReview={onReviewApproval} />;

  if (message.kind === "execution") {
    const execution = data.execution ?? {};
    return (
      <div className="rounded-xl border border-emerald-400/20 bg-emerald-500/[0.05] p-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-emerald-300">
          <Terminal size={13} /> Executed (simulated) · exit {execution.exit_code ?? 0} · {execution.duration_ms ?? 0}ms
        </div>
        <pre className="mt-2 overflow-x-auto whitespace-pre-wrap font-mono text-[11px] leading-relaxed text-emerald-100/80">{message.content}</pre>
      </div>
    );
  }

  if (message.kind === "incident") {
    return (
      <div className="rounded-xl border border-rose-400/20 bg-rose-500/[0.06] p-3">
        <div className="flex flex-wrap items-center gap-2">
          <XCircle size={14} className="text-rose-400" />
          <span className="text-xs font-semibold text-rose-200">{message.content}</span>
          {data.severity && <SeverityBadge severity={data.severity} />}
          {data.service && <span className="chip font-mono">{data.service}</span>}
          {data.count != null && <span className="chip">×{data.count}</span>}
        </div>
        {data.sample && <pre className="mt-2 overflow-x-auto font-mono text-[10px] text-rose-200/60">{data.sample}</pre>}
      </div>
    );
  }

  if (message.kind === "investigation") {
    return (
      <div className="card p-4">
        <div className="mb-2 flex items-center gap-2 text-[11px] font-medium uppercase tracking-wider text-slate-500">
          <CheckCircle2 size={12} className="text-sky-300" /> Investigation summary
          {data.mode && <span className="chip">{data.mode}</span>}
          {data.steps != null && <span className="chip">{data.steps} steps</span>}
        </div>
        <Prose text={message.content} />
      </div>
    );
  }

  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-xl rounded-br-sm border border-emerald-400/20 bg-emerald-400/10 px-3 py-2 text-sm text-emerald-50">{message.content}</div>
      </div>
    );
  }

  return (
    <div className="card p-3">
      <div className="mb-1 flex items-center gap-2 text-[10px] uppercase tracking-wider text-slate-600">
        {message.role} · {clock(message.created_at)} · {timeAgo(message.created_at)}
      </div>
      <Prose text={message.content} />
    </div>
  );
}
