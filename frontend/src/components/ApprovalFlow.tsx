import { useEffect, useState } from "react";
import { Check, Infinity as InfinityIcon, Lock, ShieldAlert, Timer, X } from "lucide-react";
import { api } from "../lib/api";
import type { Approval } from "../lib/types";
import { cn, CommandPreview, Modal, RiskBadge } from "./ui";

interface Props {
  approval: Approval | null;
  classification?: Approval["classification"];
  onClose: () => void;
  onDecided?: () => void;
}

const scopes = [
  { id: "allow_once", label: "Allow once", hint: "Run this command only", icon: Check },
  { id: "allow_always", label: "Allow always", hint: "Remember for this command", icon: InfinityIcon },
  { id: "allow_session", label: "Allow in session", hint: "Until this session ends", icon: Timer },
  { id: "deny", label: "Deny", hint: "Nothing runs", icon: X },
];

export function ApprovalModal({ approval, classification, onClose, onDecided }: Props) {
  const [scope, setScope] = useState("allow_once");
  const [password, setPassword] = useState("");
  const [confirmDanger, setConfirmDanger] = useState(false);
  const [denyReason, setDenyReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<{ kind: "ok" | "warn" | "error"; text: string } | null>(null);

  useEffect(() => {
    setScope("allow_once");
    setPassword("");
    setConfirmDanger(false);
    setDenyReason("");
    setOutcome(null);
  }, [approval?.id]);

  if (!approval) return null;

  const dangerous = classification?.dangerous ?? approval.risk === "critical";
  const reasons = classification?.dangerous_reasons ?? [];
  const requiresSudo = approval.requires_sudo;
  const notAllowlisted = classification ? !classification.allowlisted : approval.risk !== "low";
  const needsConfirm = dangerous || notAllowlisted;

  async function submit(decision: string) {
    if (!approval) return;
    setBusy(true);
    setOutcome(null);
    try {
      const body: Record<string, unknown> = { decision };
      if (password) body.password = password;
      if (confirmDanger) body.confirm_dangerous = true;
      if (decision === "deny" && denyReason.trim()) body.reason = denyReason.trim();
      const res = await api.decide(approval.id, body);
      const status = String(res.status ?? "");
      if (status === "executed") {
        setOutcome({ kind: "ok", text: String(res.stdout ?? "Command executed (simulated).") });
        onDecided?.();
      } else if (status === "password_required") {
        setOutcome({ kind: "warn", text: "sudo requires a password. Enter it below and try again." });
      } else if (status === "confirmation_required") {
        setOutcome({ kind: "warn", text: String(res.message ?? "Explicit confirmation required.") });
      } else if (status === "denied") {
        onDecided?.();
        onClose();
      } else {
        setOutcome({ kind: "warn", text: JSON.stringify(res).slice(0, 300) });
      }
    } catch (error) {
      setOutcome({ kind: "error", text: String(error) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      wide
      title={
        <div className="flex flex-wrap items-center gap-2">
          <span>Approve command</span>
          <RiskBadge risk={approval.risk} />
          {requiresSudo && (
            <span className="inline-flex items-center gap-1 rounded-md border border-amber-400/30 bg-amber-500/10 px-2 py-0.5 text-[11px] font-semibold uppercase text-amber-300">
              <Lock size={11} /> sudo
            </span>
          )}
          <span className="chip">{approval.status}</span>
        </div>
      }
    >
      <div className="space-y-4">
        <div>
          <div className="mb-1 text-xs font-medium uppercase tracking-wider text-slate-500">What will run</div>
          <CommandPreview command={approval.command} />
        </div>

        <div className="grid grid-cols-2 gap-3 text-xs">
          <div className="rounded-lg border border-white/5 bg-white/[0.02] p-3">
            <div className="text-slate-500">Target</div>
            <div className="mt-0.5 font-mono text-slate-200">{approval.target_service || "—"}</div>
          </div>
          <div className="rounded-lg border border-white/5 bg-white/[0.02] p-3">
            <div className="text-slate-500">Expected effect</div>
            <div className="mt-0.5 text-slate-300">{approval.expected_effect || "See rationale"}</div>
          </div>
          <div className="rounded-lg border border-white/5 bg-white/[0.02] p-3">
            <div className="text-slate-500">Why</div>
            <div className="mt-0.5 text-slate-300">{approval.rationale || "No rationale provided"}</div>
          </div>
          <div className="rounded-lg border border-white/5 bg-white/[0.02] p-3">
            <div className="text-slate-500">Rollback</div>
            <div className="mt-0.5 text-slate-300">{approval.rollback || "Not specified"}</div>
          </div>
        </div>

        {needsConfirm && (
          <div className={cn("rounded-lg border p-3", dangerous ? "border-rose-400/30 bg-rose-500/10" : "border-amber-400/25 bg-amber-500/[0.07]")}>
            <div className={cn("flex items-center gap-2 text-xs font-semibold uppercase tracking-wide", dangerous ? "text-rose-300" : "text-amber-300")}>
              <ShieldAlert size={14} /> {dangerous ? "Destructive pattern detected" : "Not in the command allowlist"}
            </div>
            {reasons.length > 0 && (
              <ul className={cn("mt-1 list-inside list-disc text-xs", dangerous ? "text-rose-200/80" : "text-amber-200/80")}>
                {reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            )}
            <label className={cn("mt-2 flex items-start gap-2 text-xs", dangerous ? "text-rose-200" : "text-amber-200")}>
              <input type="checkbox" className="mt-0.5 accent-rose-400" checked={confirmDanger} onChange={(event) => setConfirmDanger(event.target.checked)} />
              {dangerous
                ? "I understand this command can cause data loss or take the host down, and I explicitly confirm it."
                : "I reviewed this exact command and confirm it should run."}
            </label>
          </div>
        )}

        {requiresSudo && (
          <div className="rounded-lg border border-amber-400/20 bg-amber-500/[0.06] p-3">
            <label className="text-xs font-medium text-amber-200">sudo password</label>
            <input
              type="password"
              autoComplete="off"
              className="input mt-1"
              placeholder="••••••••"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            <p className="mt-1 text-[11px] leading-relaxed text-amber-200/60">
              Sent to the simulated executor over the local API. It is never stored or written to the audit log.
            </p>
          </div>
        )}

        <div>
          <div className="mb-2 text-xs font-medium uppercase tracking-wider text-slate-500">Permission</div>
          <div className="grid grid-cols-2 gap-2">
            {scopes.map((option) => {
              const Icon = option.icon;
              const active = scope === option.id;
              const deny = option.id === "deny";
              return (
                <button
                  key={option.id}
                  onClick={() => setScope(option.id)}
                  className={cn(
                    "flex items-start gap-2 rounded-lg border p-3 text-left transition",
                    active
                      ? deny
                        ? "border-rose-400/50 bg-rose-500/10"
                        : "border-emerald-400/50 bg-emerald-400/10"
                      : "border-white/10 bg-white/[0.02] hover:border-white/20",
                  )}
                >
                  <Icon size={15} className={active ? (deny ? "text-rose-300" : "text-emerald-300") : "text-slate-500"} />
                  <span>
                    <span className="block text-xs font-medium text-slate-200">{option.label}</span>
                    <span className="block text-[11px] text-slate-500">{option.hint}</span>
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        {scope === "deny" && (
          <div className="rounded-lg border border-rose-400/20 bg-rose-500/[0.06] p-3">
            <label className="text-xs font-medium text-rose-200">Reason (stored in the audit trail)</label>
            <textarea
              className="input mt-1 h-16 resize-none"
              placeholder="e.g. wrong target, needs a maintenance window…"
              value={denyReason}
              onChange={(event) => setDenyReason(event.target.value)}
            />
          </div>
        )}

        {outcome && (
          <div
            className={cn(
              "rounded-lg border p-3 text-xs",
              outcome.kind === "ok"
                ? "border-emerald-400/30 bg-emerald-500/10 text-emerald-200"
                : outcome.kind === "warn"
                  ? "border-amber-400/30 bg-amber-500/10 text-amber-200"
                  : "border-rose-400/30 bg-rose-500/10 text-rose-200",
            )}
          >
            <pre className="whitespace-pre-wrap font-mono text-[11px] leading-relaxed">{outcome.text}</pre>
          </div>
        )}

        <div className="flex items-center justify-between gap-3 border-t border-white/5 pt-3">
          <p className="text-[11px] text-slate-500">Nothing runs without your explicit approval. The executor in this demo is simulated.</p>
          <div className="flex gap-2">
            <button className="btn-ghost" onClick={onClose} disabled={busy}>
              Close
            </button>
            {scope === "deny" ? (
              <button className="btn-danger" onClick={() => submit("deny")} disabled={busy}>
                Deny
              </button>
            ) : (
              <button
                className="btn-primary"
                onClick={() => submit(scope)}
                disabled={busy || (needsConfirm && !confirmDanger) || (requiresSudo && !password)}
              >
                {busy ? "Running…" : "Approve & run"}
              </button>
            )}
          </div>
        </div>
      </div>
    </Modal>
  );
}
