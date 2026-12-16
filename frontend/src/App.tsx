import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  Archive,
  Boxes,
  Command,
  FileText,
  Keyboard,
  LayoutDashboard,
  Radio,
  Settings,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import { api } from "./lib/api";
import { startWs, subscribe } from "./lib/ws";
import { cn, Dot, Modal, notify, Toaster } from "./components/ui";
import { Overview } from "./pages/Overview";
import { LogsPage } from "./pages/LogsPage";
import { TopologyPage } from "./pages/TopologyPage";
import { DocsPage } from "./pages/DocsPage";
import { HistoryPage } from "./pages/HistoryPage";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SessionPage } from "./pages/SessionPage";

const nav = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "logs", label: "Live Logs", icon: Terminal },
  { id: "topology", label: "Topology", icon: Boxes },
  { id: "docs", label: "Docs", icon: FileText },
  { id: "history", label: "History", icon: Archive },
  { id: "approvals", label: "Approvals", icon: ShieldCheck },
  { id: "settings", label: "Settings", icon: Settings },
];

const shortcuts = [
  ["⌘/Ctrl + K", "Command palette"],
  ["?", "This shortcuts overlay"],
  ["Esc", "Close modal / palette"],
  ["Enter", "Send message in a session"],
  ["Shift + Enter", "New line in the composer"],
];

export default function App() {
  const [tab, setTab] = useState("overview");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [now, setNow] = useState(new Date());
  const [health, setHealth] = useState<{ llm: boolean; model: string | null } | null>(null);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [paletteQuery, setPaletteQuery] = useState("");
  const [traceToOpen, setTraceToOpen] = useState<string | null>(null);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);

  useEffect(() => {
    startWs();
    const unsubscribe = subscribe((event) => {
      if (event.type === "incident" && event.created) {
        notify(`New incident: ${event.incident?.title ?? "alert"}`, "error");
      }
      if (event.type === "incident" && event.recovered) {
        notify(`Recovered: ${event.incident?.title ?? "incident"}`, "success");
      }
      if (event.type === "approval") {
        notify(`Approval requested: ${event.approval?.title ?? "fix"}`, "info");
      }
      if (event.type === "approval_decision" && event.approval?.status === "executed") {
        notify(`Executed: ${event.approval?.title ?? "fix"}`, "success");
      }
      if (event.type === "executor") {
        notify(event.paused ? "Executor paused" : "Executor resumed", event.paused ? "error" : "success");
      }
    });
    const timer = window.setInterval(() => setNow(new Date()), 1000);
    const healthTimer = window.setInterval(() => {
      api.health().then(setHealth).catch(() => undefined);
    }, 10000);
    api.health().then(setHealth).catch(() => undefined);

    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((value) => !value);
      }
      if (event.key === "Escape") {
        setPaletteOpen(false);
        setShortcutsOpen(false);
      }
      if (event.key === "?" && !typing) {
        event.preventDefault();
        setShortcutsOpen((value) => !value);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      unsubscribe();
      window.clearInterval(timer);
      window.clearInterval(healthTimer);
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  async function openIncident(incidentId: string) {
    try {
      const session = await api.openSession(incidentId);
      setSessionId(session.id);
      setTab("session");
    } catch (error) {
      notify(String(error), "error");
    }
  }

  function openSession(id: string) {
    setSessionId(id);
    setTab("session");
  }

  const paletteItems = useMemo(() => {
    const items = nav.map((item) => ({ id: item.id, label: item.label, action: () => setTab(item.id) }));
    if (sessionId) items.push({ id: "session", label: "Current incident session", action: () => setTab("session") });
    items.push({ id: "shortcuts", label: "Keyboard shortcuts", action: () => setShortcutsOpen(true) });
    return items.filter((item) => item.label.toLowerCase().includes(paletteQuery.toLowerCase()));
  }, [paletteQuery, sessionId]);

  const activeLabel = tab === "session" ? "Incident session" : nav.find((item) => item.id === tab)?.label ?? "Not found";
  const knownTab = tab === "session" || nav.some((item) => item.id === tab);

  return (
    <div className="flex h-screen overflow-hidden">
      <aside className="flex w-14 shrink-0 flex-col border-r border-white/5 bg-ink-900/60 px-2 py-4 md:w-56 md:px-3">
        <div className="mb-6 flex items-center justify-center gap-2.5 md:justify-start md:px-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-400 text-emerald-950 shadow-[0_0_24px_-4px_rgba(52,211,153,0.6)]">
            <Activity size={17} strokeWidth={2.5} />
          </div>
          <div className="hidden md:block">
            <div className="text-sm font-semibold tracking-tight text-slate-100">Triage</div>
            <div className="text-[10px] text-slate-500">AI on-call engineer</div>
          </div>
        </div>

        <nav className="space-y-0.5">
          {nav.map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setTab(item.id)}
                className={cn(
                  "flex w-full items-center justify-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition md:justify-start",
                  active ? "bg-white/[0.07] text-slate-100 shadow-inner" : "text-slate-500 hover:bg-white/[0.03] hover:text-slate-300",
                )}
                title={item.label}
              >
                <Icon size={15} className={active ? "text-emerald-400" : ""} />
                <span className="hidden md:inline">{item.label}</span>
                {item.id === "approvals" && <span className="ml-auto hidden h-1.5 w-1.5 rounded-full bg-amber-400 md:block" />}
              </button>
            );
          })}
        </nav>

        <div className="mt-auto space-y-2 px-1">
          <button
            className="hidden w-full items-center gap-2 rounded-lg border border-white/5 px-2 py-1.5 text-[11px] text-slate-500 hover:text-slate-300 md:flex"
            onClick={() => setPaletteOpen(true)}
          >
            <Command size={12} /> Command palette
            <span className="ml-auto rounded border border-white/10 px-1 font-mono text-[9px]">⌘K</span>
          </button>
          <button className="flex w-full items-center justify-center gap-2 rounded-lg px-2 py-1.5 text-[11px] text-slate-500 hover:text-slate-300 md:hidden" onClick={() => setShortcutsOpen(true)} title="Shortcuts">
            <Keyboard size={14} />
          </button>
          <div className="hidden items-center gap-2 px-1 text-[10px] text-slate-600 md:flex">
            <Dot tone="emerald" pulse /> backend live
            <span className="ml-auto">{health?.llm ? "LLM" : "deterministic"}</span>
          </div>
          <div className="hidden px-1 pb-1 text-[10px] leading-relaxed text-slate-700 md:block">executor: simulated · no host commands</div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-3 border-b border-white/5 px-3 md:px-5">
          <div className="flex items-center gap-2 text-sm">
            <span className="hidden text-slate-600 sm:inline">Triage</span>
            <span className="hidden text-slate-700 sm:inline">/</span>
            <span className="font-medium text-slate-200">{activeLabel}</span>
          </div>
          <div className="ml-auto flex items-center gap-3 text-[11px] text-slate-500">
            <span
              className={cn(
                "inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5",
                health?.llm ? "border-emerald-400/20 bg-emerald-500/[0.07] text-emerald-300" : "border-white/10 bg-white/[0.02] text-slate-400",
              )}
            >
              <Radio size={10} /> <span className="hidden sm:inline">{health?.llm ? health.model ?? "LLM" : "no LLM key"}</span>
            </span>
            <span className="hidden font-mono tabular-nums sm:inline">{now.toLocaleTimeString([], { hour12: false })}</span>
            <span className="inline-flex items-center gap-1.5">
              <Dot tone="emerald" pulse /> live
            </span>
          </div>
        </header>

        <main className="min-h-0 flex-1 overflow-y-auto p-3 md:p-5">
          {tab === "overview" && <Overview onOpenIncident={openIncident} onNavigate={setTab} />}
          {tab === "logs" && <LogsPage initialTraceId={traceToOpen} onConsumed={() => setTraceToOpen(null)} />}
          {tab === "topology" && <TopologyPage />}
          {tab === "docs" && <DocsPage />}
          {tab === "history" && <HistoryPage onOpenSession={openSession} />}
          {tab === "approvals" && <ApprovalsPage />}
          {tab === "settings" && <SettingsPage />}
          {tab === "session" &&
            (sessionId ? (
              <SessionPage
                sessionId={sessionId}
                onBack={() => setTab("history")}
                onOpenTrace={(traceId) => {
                  setTraceToOpen(traceId);
                  setTab("logs");
                }}
              />
            ) : (
              <div className="card p-10 text-center text-xs text-slate-500">Open an incident to start a session.</div>
            ))}
          {!knownTab && (
            <div className="card p-10 text-center">
              <div className="font-mono text-3xl text-slate-600">404</div>
              <p className="mt-2 text-xs text-slate-500">That view doesn't exist.</p>
              <button className="btn-ghost mt-3" onClick={() => setTab("overview")}>
                Back to overview
              </button>
            </div>
          )}
        </main>
      </div>

      {paletteOpen && (
        <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 p-4 pt-28 backdrop-blur-sm" onMouseDown={() => setPaletteOpen(false)}>
          <div className="card w-full max-w-lg overflow-hidden bg-ink-800" onMouseDown={(event) => event.stopPropagation()}>
            <input
              autoFocus
              className="w-full border-b border-white/5 bg-transparent px-4 py-3 text-sm text-slate-200 placeholder:text-slate-500 focus:outline-none"
              placeholder="Jump to…"
              value={paletteQuery}
              onChange={(event) => setPaletteQuery(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && paletteItems[0]) {
                  paletteItems[0].action();
                  setPaletteOpen(false);
                  setPaletteQuery("");
                }
              }}
            />
            <div className="max-h-72 overflow-y-auto p-1.5">
              {paletteItems.map((item) => (
                <button
                  key={item.id}
                  className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-xs text-slate-300 hover:bg-white/[0.05]"
                  onClick={() => {
                    item.action();
                    setPaletteOpen(false);
                    setPaletteQuery("");
                  }}
                >
                  {item.label}
                </button>
              ))}
              {paletteItems.length === 0 && <div className="px-3 py-6 text-center text-xs text-slate-500">No matches.</div>}
            </div>
          </div>
        </div>
      )}

      <Modal open={shortcutsOpen} onClose={() => setShortcutsOpen(false)} title="Keyboard shortcuts">
        <div className="space-y-1.5">
          {shortcuts.map(([keys, label]) => (
            <div key={keys} className="flex items-center justify-between rounded-md px-2 py-1.5 text-xs text-slate-300 hover:bg-white/[0.03]">
              <span>{label}</span>
              <kbd className="rounded border border-white/10 bg-white/[0.04] px-1.5 py-0.5 font-mono text-[10px] text-slate-400">{keys}</kbd>
            </div>
          ))}
        </div>
      </Modal>

      <Toaster />
    </div>
  );
}
