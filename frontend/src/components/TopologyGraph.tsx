import { useRef, useState } from "react";
import type { HealthMap } from "../lib/types";
import { cn, Dot } from "./ui";

interface Props {
  topology: Record<string, string[]>;
  health?: HealthMap;
  highlight?: string[];
  selected?: string;
  onSelect?: (name: string) => void;
}

const NODE_W = 118;
const NODE_H = 34;
const WIDTH = 820;

function statusTone(status?: string) {
  switch (status) {
    case "fault_injected":
      return { fill: "rgba(249,115,22,0.12)", stroke: "rgba(249,115,22,0.65)", text: "#fdba74", dot: "#fb923c" };
    case "erroring":
      return { fill: "rgba(244,63,94,0.12)", stroke: "rgba(244,63,94,0.6)", text: "#fda4af", dot: "#fb7185" };
    case "degraded":
      return { fill: "rgba(245,158,11,0.12)", stroke: "rgba(245,158,11,0.55)", text: "#fcd34d", dot: "#fbbf24" };
    case "recovering":
      return { fill: "rgba(56,189,248,0.10)", stroke: "rgba(56,189,248,0.5)", text: "#bae6fd", dot: "#38bdf8" };
    case "healthy":
      return { fill: "rgba(52,211,153,0.08)", stroke: "rgba(52,211,153,0.45)", text: "#a7f3d0", dot: "#34d399" };
    default:
      return { fill: "rgba(148,163,184,0.06)", stroke: "rgba(148,163,184,0.25)", text: "#cbd5e1", dot: "#64748b" };
  }
}

const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(max, value));

export function TopologyGraph({ topology, health, highlight = [], selected, onSelect }: Props) {
  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  const [hovered, setHovered] = useState<string | null>(null);
  const drag = useRef<{ startX: number; startY: number; originX: number; originY: number; scale: number } | null>(null);

  const nodes = Object.keys(topology);
  if (!nodes.length) return null;

  const depth: Record<string, number> = {};
  const parents: Record<string, string[]> = {};
  nodes.forEach((node) => (parents[node] = []));
  nodes.forEach((node) => topology[node]?.forEach((dep) => parents[dep]?.push(node)));

  const queue = nodes.filter((node) => parents[node].length === 0);
  queue.forEach((node) => (depth[node] = 0));
  while (queue.length) {
    const node = queue.shift()!;
    for (const dep of topology[node] ?? []) {
      const next = Math.max(depth[dep] ?? 0, depth[node] + 1);
      if (depth[dep] !== next) {
        depth[dep] = next;
        queue.push(dep);
      }
    }
  }
  nodes.forEach((node) => (depth[node] = depth[node] ?? 0));

  const layers: string[][] = [];
  nodes.forEach((node) => {
    (layers[depth[node]] ??= []).push(node);
  });

  const rowH = 100;
  const height = layers.length * rowH + 20;
  const positions: Record<string, { x: number; y: number }> = {};
  layers.forEach((layer, d) => {
    layer.forEach((node, i) => {
      positions[node] = { x: (WIDTH / (layer.length + 1)) * (i + 1) - NODE_W / 2, y: 20 + d * rowH };
    });
  });

  const highlighted = new Set(highlight);

  function zoom(factor: number) {
    setView((current) => {
      const k = clamp(current.k * factor, 0.4, 3);
      const cx = WIDTH / 2;
      const cy = height / 2;
      return { k, x: cx - (cx - current.x) * (k / current.k), y: cy - (cy - current.y) * (k / current.k) };
    });
  }

  return (
    <div className="relative">
      <div className="absolute right-1 top-1 z-10 flex gap-1">
        <button className="btn-ghost h-6 w-6 !p-0 text-xs" onClick={() => zoom(1.2)} aria-label="Zoom in">+</button>
        <button className="btn-ghost h-6 w-6 !p-0 text-xs" onClick={() => zoom(0.8)} aria-label="Zoom out">−</button>
        <button className="btn-ghost h-6 px-1.5 text-[10px]" onClick={() => setView({ x: 0, y: 0, k: 1 })}>reset</button>
      </div>

      <svg
        viewBox={`0 0 ${WIDTH} ${height}`}
        className="w-full cursor-grab touch-none select-none active:cursor-grabbing"
        onMouseDown={(event) => {
          if ((event.target as Element).closest("[data-node]")) return;
          const scale = WIDTH / event.currentTarget.clientWidth;
          drag.current = { startX: event.clientX, startY: event.clientY, originX: view.x, originY: view.y, scale };
        }}
        onMouseMove={(event) => {
          if (!drag.current) return;
          setView((current) => ({
            ...current,
            x: drag.current!.originX + (event.clientX - drag.current!.startX) * drag.current!.scale,
            y: drag.current!.originY + (event.clientY - drag.current!.startY) * drag.current!.scale,
          }));
        }}
        onMouseUp={() => (drag.current = null)}
        onMouseLeave={() => {
          drag.current = null;
          setHovered(null);
        }}
      >
        <defs>
          <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 0 L 10 5 L 0 10 z" fill="rgba(148,163,184,0.45)" />
          </marker>
        </defs>

        <g transform={`translate(${view.x} ${view.y}) scale(${view.k})`}>
          {Object.entries(topology).map(([source, deps]) =>
            (deps ?? []).map((target) => {
              const from = positions[source];
              const to = positions[target];
              if (!from || !to) return null;
              const x1 = from.x + NODE_W / 2;
              const y1 = from.y + NODE_H;
              const x2 = to.x + NODE_W / 2;
              const y2 = to.y;
              const mid = (y1 + y2) / 2;
              const active = highlighted.has(source) || highlighted.has(target);
              return (
                <path
                  key={`${source}-${target}`}
                  d={`M ${x1} ${y1} C ${x1} ${mid}, ${x2} ${mid}, ${x2} ${y2 - 6}`}
                  fill="none"
                  stroke={active ? "rgba(251,113,133,0.55)" : "rgba(148,163,184,0.25)"}
                  strokeWidth={active ? 1.6 : 1}
                  markerEnd="url(#arrow)"
                  className="transition-all duration-300"
                />
              );
            }),
          )}

          {nodes.map((node) => {
            const pos = positions[node];
            const status = health?.[node]?.status;
            const tone = statusTone(status);
            const isSelected = selected === node;
            const isHighlighted = highlighted.has(node);
            const isHovered = hovered === node;
            return (
              <g
                key={node}
                data-node
                transform={`translate(${pos.x}, ${pos.y})`}
                onClick={() => onSelect?.(node)}
                onMouseEnter={() => setHovered(node)}
                className={onSelect ? "cursor-pointer" : ""}
              >
                {isHighlighted && (
                  <rect
                    x={-4}
                    y={-4}
                    width={NODE_W + 8}
                    height={NODE_H + 8}
                    rx={10}
                    fill="rgba(251,113,133,0.05)"
                    stroke="rgba(251,113,133,0.6)"
                    strokeDasharray="4 3"
                    className="animate-pulse"
                  />
                )}
                <rect
                  width={NODE_W}
                  height={NODE_H}
                  rx={7}
                  fill={tone.fill}
                  stroke={isSelected ? "#fb7185" : tone.stroke}
                  strokeWidth={isSelected ? 2 : isHovered ? 1.6 : 1}
                  className="transition-all duration-200"
                />
                <circle cx={12} cy={NODE_H / 2} r={3} fill={tone.dot} className={status && status !== "healthy" ? "animate-pulse-dot" : ""} />
                <text x={22} y={NODE_H / 2 + 4} fill={tone.text} fontSize={11.5} fontFamily="ui-monospace, monospace">
                  {node}
                </text>
                {health?.[node]?.p95_latency_ms ? (
                  <text x={NODE_W - 8} y={NODE_H / 2 + 4} fill="rgba(148,163,184,0.6)" fontSize={8.5} textAnchor="end" fontFamily="ui-monospace, monospace">
                    {Math.round(health[node].p95_latency_ms!)}ms
                  </text>
                ) : null}
              </g>
            );
          })}
        </g>
      </svg>

      {hovered && (
        <div className="mt-1 rounded-lg border border-white/5 bg-black/25 p-2.5 text-[11px]">
          <div className="flex items-center gap-2 font-mono text-slate-200">
            <Dot tone={health?.[hovered]?.status === "erroring" ? "rose" : health?.[hovered]?.status === "fault_injected" ? "orange" : "emerald"} />
            {hovered}
            <span className="ml-auto text-[10px] text-slate-500">{health?.[hovered]?.status ?? "unknown"}</span>
          </div>
          <div className="mt-1 grid gap-0.5 text-slate-500">
            <span>depends on: {topology[hovered]?.join(", ") || "none"}</span>
            <span>depended on by: {parents[hovered]?.join(", ") || "none"}</span>
            {health?.[hovered] && (
              <span>
                {Math.round((health[hovered].error_rate ?? 0) * 100)}% err · p95 {Math.round(health[hovered].p95_latency_ms ?? 0)}ms
              </span>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export function GraphLegend() {
  return (
    <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
      {[
        ["healthy", "bg-emerald-400"],
        ["degraded", "bg-amber-400"],
        ["erroring", "bg-rose-400"],
        ["recovering", "bg-sky-400"],
        ["fault injected", "bg-orange-400"],
      ].map(([label, cls]) => (
        <span key={label} className="inline-flex items-center gap-1.5">
          <span className={cn("h-2 w-2 rounded-full", cls)} />
          {label}
        </span>
      ))}
      <span className="inline-flex items-center gap-1.5">
        <span className="h-2 w-2 rounded-full border-2 border-rose-400" /> root cause
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="h-2 w-2 rounded-sm border border-dashed border-rose-400" /> blast radius
      </span>
    </div>
  );
}
