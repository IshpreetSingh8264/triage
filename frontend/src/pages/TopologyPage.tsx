import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { HealthMap } from "../lib/types";
import { GraphLegend, TopologyGraph } from "../components/TopologyGraph";
import { Card, Dot } from "../components/ui";

function dependentsOf(topology: Record<string, string[]>, root: string): string[] {
  const reverse: Record<string, string[]> = {};
  Object.entries(topology).forEach(([source, deps]) => deps.forEach((dep) => (reverse[dep] ??= []).push(source)));
  const seen: string[] = [];
  const queue = [root];
  while (queue.length) {
    const node = queue.shift()!;
    for (const next of reverse[node] ?? []) {
      if (!seen.includes(next)) {
        seen.push(next);
        queue.push(next);
      }
    }
  }
  return seen;
}

export function TopologyPage() {
  const [health, setHealth] = useState<HealthMap>({});
  const [topology, setTopology] = useState<Record<string, string[]>>({});
  const [selected, setSelected] = useState<string>("");
  const [showBlast, setShowBlast] = useState(true);

  useEffect(() => {
    const load = () =>
      api
        .services()
        .then((data) => {
          setHealth(data.health);
          setTopology(data.topology);
        })
        .catch(() => undefined);
    load();
    const timer = window.setInterval(load, 5000);
    return () => window.clearInterval(timer);
  }, []);

  const blast = selected && showBlast ? dependentsOf(topology, selected) : [];
  const affected = selected ? [selected, ...blast] : [];

  return (
    <div className="grid gap-5 xl:grid-cols-[1.7fr_1fr]">
      <Card className="p-4">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-200">Service dependency graph</h2>
            <p className="text-[11px] text-slate-500">Parsed from architecture docs + declared compose dependencies. Click a node.</p>
          </div>
          <button className="btn-ghost px-2 py-1 text-[11px]" onClick={() => setShowBlast((value) => !value)}>
            {showBlast ? "Hide blast radius" : "Show blast radius"}
          </button>
        </div>
        <TopologyGraph topology={topology} health={health} selected={selected} onSelect={setSelected} highlight={blast} />
        <div className="mt-3">
          <GraphLegend />
        </div>
      </Card>

      <div className="space-y-4">
        <Card className="p-4">
          <h3 className="text-sm font-semibold text-slate-200">{selected ? `Blast radius · ${selected}` : "Blast radius"}</h3>
          {!selected && <p className="mt-1 text-xs text-slate-500">Select a service to see everything that depends on it.</p>}
          {selected && (
            <>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {affected.map((name, index) => (
                  <span key={name} className={`chip font-mono ${index === 0 ? "border-rose-400/40 bg-rose-500/10 text-rose-200" : ""}`}>
                    {name}
                  </span>
                ))}
              </div>
              <p className="mt-3 text-xs leading-relaxed text-slate-400">
                If <span className="font-mono text-slate-200">{selected}</span> fails, {blast.length ? `${blast.length} upstream service(s) can fail with it` : "no upstream services depend on it directly"}.
              </p>
            </>
          )}
        </Card>

        <Card className="p-4">
          <h3 className="mb-2 text-sm font-semibold text-slate-200">Services</h3>
          <div className="space-y-1.5">
            {Object.keys(topology).map((name) => {
              const data = health[name];
              const tone = data?.status === "fault_injected" ? "orange" : data?.status === "erroring" ? "rose" : data?.status === "degraded" ? "amber" : "emerald";
              return (
                <button key={name} onClick={() => setSelected(name)} className="flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-left hover:bg-white/[0.03]">
                  <span className="flex items-center gap-2 font-mono text-xs text-slate-300">
                    <Dot tone={tone} /> {name}
                  </span>
                  <span className="text-[10px] text-slate-500">
                    {Math.round((data?.error_rate ?? 0) * 100)}% err · {Math.round(data?.p95_latency_ms ?? 0)}ms
                  </span>
                </button>
              );
            })}
          </div>
        </Card>
      </div>
    </div>
  );
}
