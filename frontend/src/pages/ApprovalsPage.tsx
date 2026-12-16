import { useEffect, useState } from "react";
import { Ban, Lock, ShieldCheck } from "lucide-react";
import { ApprovalModal } from "../components/ApprovalFlow";
import { Badge, Card, RiskBadge, notify } from "../components/ui";
import { api } from "../lib/api";
import type { Approval, AuditEvent, PermissionRule } from "../lib/types";
import { shortDate } from "../lib/format";

export function ApprovalsPage() {
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [rules, setRules] = useState<PermissionRule[]>([]);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [paused, setPaused] = useState(false);
  const [review, setReview] = useState<Approval | null>(null);

  async function load() {
    const [approvalsData, rulesData, auditData, executor] = await Promise.all([api.approvals(), api.permissions(), api.audit(), api.executor()]);
    setApprovals(approvalsData);
    setRules(rulesData);
    setAudit(auditData);
    setPaused(executor.paused);
  }

  useEffect(() => {
    load().catch(() => undefined);
  }, []);

  async function toggleExecutor() {
    const result = await api.pauseExecutor(!paused);
    setPaused(result.paused);
    notify(result.paused ? "Executor paused" : "Executor resumed", "success");
  }

  const pending = approvals.filter((item) => item.status === "pending");
  const decided = approvals.filter((item) => item.status !== "pending");

  return (
    <div className="space-y-5">
      <div className="grid gap-4 xl:grid-cols-[1.4fr_1fr]">
        <Card className="p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
              <ShieldCheck size={15} className="text-emerald-400" /> Pending approvals
            </h2>
            <button className={`btn-ghost px-2 py-1 text-[11px] ${paused ? "border-rose-400/30 text-rose-300" : ""}`} onClick={toggleExecutor}>
              {paused ? "Executor paused — resume" : "Pause executor"}
            </button>
          </div>
          <div className="space-y-2">
            {pending.map((approval) => (
              <div key={approval.id} className="rounded-lg border border-white/10 bg-white/[0.02] p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-medium text-slate-200">{approval.title}</span>
                  <RiskBadge risk={approval.risk} />
                  {approval.requires_sudo && <Badge className="border-amber-400/30 bg-amber-500/10 text-amber-300"><Lock size={10} /> sudo</Badge>}
                </div>
                <pre className="mt-1.5 overflow-x-auto font-mono text-[11px] text-emerald-200/90">{approval.command}</pre>
                <div className="mt-2 flex justify-end">
                  <button className="btn-primary px-2.5 py-1 text-[11px]" onClick={() => setReview(approval)}>
                    Review & decide
                  </button>
                </div>
              </div>
            ))}
            {pending.length === 0 && <div className="rounded-lg border border-dashed border-white/10 p-6 text-center text-xs text-slate-500">No pending approvals.</div>}
          </div>

          <h3 className="mb-2 mt-5 text-xs font-semibold uppercase tracking-wider text-slate-500">Decision history</h3>
          <div className="max-h-64 space-y-1 overflow-y-auto">
            {decided.map((approval) => (
              <div key={approval.id} className="flex items-center gap-2 rounded-md px-2 py-1.5 text-[11px] hover:bg-white/[0.02]">
                <span className={`h-1.5 w-1.5 rounded-full ${approval.status === "executed" ? "bg-emerald-400" : "bg-rose-400"}`} />
                <span className="truncate text-slate-300">{approval.title}</span>
                <span className="ml-auto text-slate-600">{approval.scope ?? approval.status}</span>
                <span className="text-slate-600">{shortDate(approval.decided_at ?? approval.created_at)}</span>
              </div>
            ))}
            {decided.length === 0 && <div className="px-2 py-4 text-center text-[11px] text-slate-600">Nothing decided yet.</div>}
          </div>
        </Card>

        <div className="space-y-4">
          <Card className="p-4">
            <h2 className="mb-2 text-sm font-semibold text-slate-200">Stored permission rules</h2>
            <div className="space-y-1.5">
              {rules.map((rule) => (
                <div key={rule.id} className="flex items-center gap-2 rounded-md border border-white/5 px-2 py-1.5">
                  <span className="chip">{rule.scope}</span>
                  <code className="min-w-0 flex-1 truncate font-mono text-[10px] text-slate-400">{rule.pattern}</code>
                  <button className="text-slate-500 hover:text-rose-300" onClick={async () => { await api.deletePermission(rule.id); await load(); }}>
                    <Ban size={12} />
                  </button>
                </div>
              ))}
              {rules.length === 0 && <div className="p-4 text-center text-[11px] text-slate-600">No rules. "Allow always" creates one.</div>}
            </div>
          </Card>

          <Card className="p-4">
            <h2 className="mb-2 text-sm font-semibold text-slate-200">Audit log</h2>
            <div className="max-h-72 space-y-1 overflow-y-auto font-mono text-[10px]">
              {audit.map((event) => (
                <div key={event.id} className="flex gap-2 border-b border-white/[0.03] py-1 text-slate-500">
                  <span className="text-slate-600">{shortDate(event.ts)}</span>
                  <span className={event.decision === "denied" ? "text-rose-300" : "text-emerald-300"}>{event.decision}</span>
                  <span className="truncate">{event.command}</span>
                  <span className="ml-auto text-slate-600">{event.scope}</span>
                </div>
              ))}
              {audit.length === 0 && <div className="py-4 text-center text-[11px] text-slate-600">No audit events.</div>}
            </div>
          </Card>
        </div>
      </div>

      <ApprovalModal approval={review} onClose={() => setReview(null)} onDecided={load} />
    </div>
  );
}
