import { useEffect, useState } from "react";
import { Cpu, Loader2, RefreshCw, ShieldAlert, SlidersHorizontal, Zap } from "lucide-react";
import { api } from "../lib/api";
import type { HealthMap, LlmConfig, LlmPing } from "../lib/types";
import { Card, Dot, notify } from "../components/ui";

const modes = ["latency", "error", "crash", "bad_deploy", "db_latency", "db_down", "noisy"];

export function SettingsPage() {
  const [health, setHealth] = useState<{ llm: boolean; model: string | null; demo_mode: boolean } | null>(null);
  const [services, setServices] = useState<HealthMap>({});
  const [faults, setFaults] = useState<Record<string, { mode: string; value?: number }>>({});
  const [mode, setMode] = useState("latency");
  const [value, setValue] = useState("2");
  const [paused, setPaused] = useState(false);
  const [llm, setLlm] = useState<LlmConfig | null>(null);
  const [ping, setPing] = useState<LlmPing | null>(null);
  const [baseUrl, setBaseUrl] = useState("");
  const [selectedModel, setSelectedModel] = useState("");
  const [pinging, setPinging] = useState(false);
  const [savingModel, setSavingModel] = useState(false);

  async function pingModels(url?: string) {
    setPinging(true);
    try {
      const result = await api.llmPing(url ?? baseUrl);
      setPing(result);
      if (result.ok) {
        const ids = result.models.map((item) => item.id);
        setSelectedModel((prev) =>
          ids.includes(prev)
            ? prev
            : ids.includes(llm?.model ?? "")
              ? llm!.model
              : ids.find((id) => id.includes("subq")) ?? ids[0] ?? "",
        );
      }
    } catch (error) {
      setPing({ ok: false, base_url: url ?? baseUrl, models: [], error: String(error) });
    } finally {
      setPinging(false);
    }
  }

  async function useModel() {
    if (!selectedModel) return;
    setSavingModel(true);
    try {
      const data = await api.llmSelect(selectedModel, baseUrl);
      setLlm(data);
      notify(`Model set to ${data.model}`, "success");
    } catch (error) {
      notify(String(error), "error");
    } finally {
      setSavingModel(false);
    }
  }

  useEffect(() => {
    (async () => {
      try {
        const data = await api.llmConfig();
        setLlm(data);
        setBaseUrl(data.base_url);
        setSelectedModel(data.model);
        await pingModels(data.base_url);
      } catch {
        // backend may still be starting
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function refresh() {
    const [healthData, servicesData, faultsData, executor] = await Promise.all([api.health(), api.services(), api.faults(), api.executor()]);
    setHealth(healthData);
    setServices(servicesData.health);
    setFaults(faultsData);
    setPaused(executor.paused);
  }

  useEffect(() => {
    refresh().catch(() => undefined);
  }, []);

  async function inject(service: string) {
    await api.setFault(service, mode, value ? Number(value) : undefined);
    notify(`Injected ${mode} on ${service}`, "success");
    await refresh();
  }

  async function clear(service: string) {
    await api.clearFault(service);
    await refresh();
  }

  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Card className="p-4">
        <div className="mb-3 flex items-center gap-2">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
            <Zap size={15} className="text-amber-300" /> Fault injection
          </h2>
          <a className="ml-auto text-[11px] text-emerald-300 hover:underline" href="/injector.html" target="_blank" rel="noreferrer">
            Open injector ↗
          </a>
        </div>
        <p className="mb-3 text-[11px] text-slate-500">Break a service on purpose. The monitor will pick it up from the logs.</p>
        <div className="mb-4 flex flex-wrap gap-2">
          <select className="input w-36" value={mode} onChange={(event) => setMode(event.target.value)}>
            {modes.map((item) => (
              <option key={item}>{item}</option>
            ))}
          </select>
          <input className="input w-24" value={value} onChange={(event) => setValue(event.target.value)} placeholder="value" />
        </div>
        <div className="space-y-2">
          {Object.keys(services).map((service) => (
            <div key={service} className="flex flex-wrap items-center gap-2 rounded-lg border border-white/5 px-2.5 py-2">
              <Dot tone={faults[service] ? "orange" : services[service]?.status === "erroring" ? "rose" : "emerald"} />
              <span className="w-24 font-mono text-xs text-slate-300">{service}</span>
              {faults[service] ? (
                <span className="chip border-orange-400/30 font-mono text-orange-300">
                  {faults[service].mode}
                  {faults[service].value ? ` · ${faults[service].value}` : ""}
                </span>
              ) : (
                <span className="text-[11px] text-slate-600">no fault</span>
              )}
              <div className="ml-auto flex gap-1.5">
                <button className="btn-ghost px-2 py-0.5 text-[11px]" onClick={() => inject(service)}>
                  Inject
                </button>
                <button className="btn-ghost px-2 py-0.5 text-[11px] text-rose-300" onClick={() => clear(service)} disabled={!faults[service]}>
                  Clear
                </button>
              </div>
            </div>
          ))}
        </div>
      </Card>

      <div className="space-y-4">
        <Card className="p-4">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
              <Cpu size={15} className="text-emerald-300" /> Model
            </h2>
            <button className="btn-ghost px-2 py-1 text-[11px]" onClick={() => pingModels()} disabled={pinging}>
              {pinging ? <Loader2 size={12} className="animate-spin" /> : <RefreshCw size={12} />} Ping provider
            </button>
          </div>
          <div className="space-y-2">
            <label className="text-[11px] text-slate-500">Base URL</label>
            <input className="input" value={baseUrl} onChange={(event) => setBaseUrl(event.target.value)} placeholder="https://opencode.ai/inference/go/v1" />
            <div className="flex flex-wrap items-center gap-2 text-[11px]">
              <span className={ping?.ok ? "text-emerald-300" : "text-amber-300"}>
                {ping
                  ? ping.ok
                    ? `${ping.count} models live from the provider`
                    : `ping failed: ${(ping.error ?? "unknown").slice(0, 90)}`
                  : "not pinged yet"}
              </span>
              {llm?.key_hint && <span className="chip ml-auto font-mono">key {llm.key_hint}</span>}
            </div>
            <div className="flex gap-2">
              <select className="input flex-1" value={selectedModel} onChange={(event) => setSelectedModel(event.target.value)}>
                {!ping?.models.length && <option value={selectedModel}>{selectedModel || "no models"}</option>}
                {ping?.models.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name} ({item.id})
                  </option>
                ))}
              </select>
              <button className="btn-primary px-2.5 py-1 text-[11px]" onClick={useModel} disabled={savingModel || !selectedModel}>
                Use
              </button>
            </div>
            <div className="text-[11px] text-slate-500">
              Current: <span className="font-mono text-slate-300">{llm?.model ?? "none"}</span> · {llm?.live ? "LLM ready" : "LLM not ready"}
            </div>
            <p className="text-[10px] leading-relaxed text-slate-600">
              The list is fetched live from the provider every time; nothing is hardcoded. The selection is saved and applied without a restart.
            </p>
          </div>
        </Card>

        <Card className="p-4">
          <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-200">
            <Cpu size={15} className="text-sky-300" /> Runtime
          </h2>
          <div className="space-y-1.5 text-xs text-slate-400">
            <div className="flex justify-between">
              <span>LLM</span>
              <span className={health?.llm ? "text-emerald-300" : "text-amber-300"}>{health?.llm ? `connected · ${health.model}` : "not configured (deterministic mode)"}</span>
            </div>
            <div className="flex justify-between">
              <span>Executor</span>
              <span className="text-slate-300">{paused ? "paused" : "active"} · simulated</span>
            </div>
            <div className="flex justify-between">
              <span>Demo mode</span>
              <span className="text-slate-300">{String(health?.demo_mode)}</span>
            </div>
          </div>
          <div className="mt-3 rounded-lg border border-white/5 bg-black/20 p-2.5 font-mono text-[10px] leading-relaxed text-slate-500">
            LLM_BASE_URL / LLM_API_KEY / LLM_MODEL in backend/backend.env
          </div>
        </Card>

        <Card className="p-4">
          <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-200">
            <ShieldAlert size={15} className="text-rose-300" /> Safety policy
          </h2>
          <ul className="space-y-1.5 text-[11px] leading-relaxed text-slate-400">
            <li>• Every command is classified server-side: allowlist, unknown, or destructive regex.</li>
            <li>• Nothing executes without an explicit decision: allow once, always, session, or deny.</li>
            <li>• Destructive matches require an extra confirmation, even after allowing.</li>
            <li>• sudo passwords are passed via stdin, never stored, never written to the audit log.</li>
            <li>• "Allow always" rules are visible and revocable in Approvals.</li>
            <li>• The executor can be paused globally at any time.</li>
          </ul>
        </Card>

        <Card className="p-4">
          <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-200">
            <SlidersHorizontal size={15} className="text-emerald-300" /> Monitor rules
          </h2>
          <p className="text-[11px] leading-relaxed text-slate-500">
            Regex rules live in <code className="text-slate-300">monitor/rules.yaml</code> and are re-read every scan. The monitor runs every 5s, clusters duplicate hits, and opens incidents without any LLM calls.
          </p>
        </Card>
      </div>
    </div>
  );
}
