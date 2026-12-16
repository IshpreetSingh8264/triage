import type {
  Approval,
  AuditEvent,
  Diagnosis,
  Doc,
  HealthMap,
  Incident,
  LogLine,
  Message,
  PermissionRule,
  SessionDetail,
  SessionItem,
  Stats,
  TraceResponse,
  LlmConfig,
  LlmPing,
  ErrorGroup,
  SystemInvestigation,
} from "./types";

const BASE = import.meta.env.VITE_API_BASE ?? "";

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData) && !headers.has("content-type")) {
    headers.set("content-type", "application/json");
  }
  const res = await fetch(`${BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status}: ${text.slice(0, 300)}`);
  }
  return (await res.json()) as T;
}

const json = (body: unknown) => ({
  method: "POST",
  body: JSON.stringify(body),
});

export const api = {
  health: () => request<{ status: string; llm: boolean; model: string | null; demo_mode: boolean }>("/api/health"),

  incidents: () => request<Incident[]>("/api/incidents"),
  incident: (id: string) => request<Incident>(`/api/incidents/${id}`),
  openSession: (incidentId: string) => request<SessionItem>(`/api/incidents/${incidentId}/session`, { method: "POST" }),
  patchIncident: (id: string, body: Record<string, unknown>) =>
    request<Incident>(`/api/incidents/${id}`, { method: "PATCH", body: JSON.stringify(body), headers: { "content-type": "application/json" } }),

  sessions: (status?: string) => request<SessionItem[]>(`/api/sessions${status ? `?status=${status}` : ""}`),
  session: (id: string) => request<SessionDetail>(`/api/sessions/${id}`),
  patchSession: (id: string, body: Record<string, unknown>) =>
    request<SessionItem>(`/api/sessions/${id}`, { method: "PATCH", body: JSON.stringify(body), headers: { "content-type": "application/json" } }),
  deleteSession: (id: string) => request<{ deleted: string }>(`/api/sessions/${id}`, { method: "DELETE" }),
  postMessage: (id: string, content: string, investigate = false) =>
    request<{ message: Message; investigation: string | null }>(`/api/sessions/${id}/messages`, json({ content, investigate })),
  diagnose: (id: string) => request<{ status: string }>(`/api/sessions/${id}/diagnose`, { method: "POST" }),
  investigate: (id: string) => request<{ status: string }>(`/api/sessions/${id}/investigate`, { method: "POST" }),

  faults: () => request<Record<string, { mode: string; value?: number }>>("/api/faults"),
  setFault: (service: string, mode: string, value?: number) =>
    request<Record<string, unknown>>("/api/faults", json({ service, mode, value })),
  clearFault: (service: string) => request<Record<string, unknown>>(`/api/faults/${service}`, { method: "DELETE" }),
  services: () => request<{ health: HealthMap; topology: Record<string, string[]> }>("/api/services"),

  recentLogs: (params: { service?: string; limit?: number; minutes?: number } = {}) => {
    const q = new URLSearchParams();
    if (params.service) q.set("service", params.service);
    if (params.limit) q.set("limit", String(params.limit));
    if (params.minutes) q.set("minutes", String(params.minutes));
    return request<LogLine[]>(`/api/logs/recent?${q.toString()}`);
  },

  approvals: (status?: string) => request<Approval[]>(`/api/approvals${status ? `?status=${status}` : ""}`),
  proposeFix: (sessionId: string, fix: Record<string, unknown>) =>
    request<Approval>(`/api/sessions/${sessionId}/fixes`, json({ fix })),
  decide: (approvalId: string, body: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/api/approvals/${approvalId}/decision`, json(body)),
  permissions: () => request<PermissionRule[]>("/api/permissions"),
  deletePermission: (id: string) => request<{ deleted: string }>(`/api/permissions/${id}`, { method: "DELETE" }),
  audit: () => request<AuditEvent[]>("/api/audit"),
  executor: () => request<{ paused: boolean; simulated: boolean }>("/api/executor"),
  pauseExecutor: (paused: boolean) =>
    request<{ paused: boolean }>("/api/executor/pause", json({ paused })),

  docs: () => request<Doc[]>("/api/docs"),
  createTextDoc: (name: string, text: string, kind = "runbook") =>
    request<Doc & { topology: { nodes: string[]; edges: [string, string][] } }>("/api/docs/text", json({ name, text, kind })),
  trace: (traceId: string) => request<TraceResponse>(`/api/traces/${traceId}`),
  stats: () => request<Stats>("/api/stats"),
  llmConfig: () => request<LlmConfig>("/api/llm"),
  llmPing: (baseUrl?: string) => request<LlmPing>("/api/llm/ping", json({ base_url: baseUrl })),
  llmSelect: (model: string, baseUrl?: string) => request<LlmConfig>("/api/llm/select", json({ model, base_url: baseUrl })),
  groups: (status?: string) =>
    request<{ groups: ErrorGroup[]; counts: Record<string, number> }>(`/api/groups${status ? `?status=${status}` : ""}`),
  resolveGroup: (id: string, status = "resolved") => request<ErrorGroup>(`/api/groups/${id}/resolve`, json({ status })),
  systemInvestigate: () => request<SystemInvestigation>("/api/system/investigate", { method: "POST" }),
  uploadDoc: (file: File, kind: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("kind", kind);
    return request<Doc & { topology: { nodes: string[]; edges: [string, string][] }; note?: string | null }>("/api/docs", {
      method: "POST",
      body: form,
    });
  },
  deleteDoc: (id: string) => request<{ deleted: string }>(`/api/docs/${id}`, { method: "DELETE" }),
  seedDemo: () => request<{ created: { id: string; name: string }[]; skipped: string[] }>("/api/demo/seed", { method: "POST" }),
};

export type { Approval, AuditEvent, Diagnosis, Doc, Incident, LogLine, Message, PermissionRule, SessionItem };
