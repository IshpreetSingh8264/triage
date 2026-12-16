export interface Incident {
  id: string;
  service: string;
  rule: string;
  severity: string;
  title: string;
  template: string;
  sample: string;
  count: number;
  first_seen: number;
  last_seen: number;
  trace_id?: string | null;
  status: string;
  created_at: string;
}

export interface SessionItem {
  id: string;
  incident_id?: string | null;
  title: string;
  status: string;
  summary?: string | null;
  created_at: string;
  updated_at: string;
  service?: string | null;
  severity?: string | null;
  incident_title?: string | null;
  incident_status?: string | null;
  incident_resolved_at?: string | null;
}

export interface ErrorGroup {
  id: string;
  fingerprint: string;
  service: string;
  rule: string;
  template: string;
  sample: string;
  count: number;
  status: string;
  first_seen: number;
  last_seen: number;
  resolved_at: string | null;
  resolved_by: string;
  session_id: string | null;
}

export interface SystemInvestigation {
  session: SessionItem;
  started: boolean;
  open_groups: number;
  status?: string;
}

export interface Message {
  id: string;
  session_id: string;
  role: string;
  kind: string;
  content: string;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  data: any;
  created_at: string;
}

export interface SessionDetail {
  session: SessionItem;
  messages: Message[];
}

export interface Approval {
  id: string;
  session_id: string;
  title: string;
  command: string;
  risk: string;
  target_service: string;
  rationale: string;
  expected_effect: string;
  rollback: string;
  requires_sudo: boolean;
  status: string;
  scope?: string | null;
  result: string;
  created_at: string;
  decided_at?: string | null;
  executed_at?: string | null;
  classification?: {
    risk: string;
    dangerous: boolean;
    dangerous_reasons: string[];
    allowlisted: boolean;
    requires_sudo: boolean;
  };
}

export interface PermissionRule {
  id: string;
  pattern: string;
  scope: string;
  session_id?: string | null;
  created_at: string;
}

export interface AuditEvent {
  id: string;
  ts: string;
  session_id?: string | null;
  approval_id?: string | null;
  actor: string;
  action: string;
  command: string;
  decision: string;
  scope: string;
  result: string;
}

export interface Doc {
  id: string;
  name: string;
  kind: string;
  path: string;
  text: string;
  topology_json: string;
  created_at: string;
}

export interface ServiceHealth {
  status: string;
  injected_fault?: { mode: string; value?: number } | null;
  requests?: number;
  errors?: number;
  error_rate?: number;
  p95_latency_ms?: number;
}

export type HealthMap = Record<string, ServiceHealth>;

export interface LogLine {
  ts: string;
  level: string;
  service: string;
  msg: string;
  trace_id?: string | null;
  span_id?: string | null;
  parent_span_id?: string | null;
  latency_ms?: number;
  downstream?: string;
  http_status?: number;
  error_type?: string;
  [key: string]: unknown;
}

export interface FixSuggestion {
  title: string;
  command: string;
  why?: string;
  risk?: string;
  rollback?: string;
  requires_sudo?: boolean;
  expected_effect?: string;
  target_service?: string;
}

export interface Citation {
  kind: string;
  label: string;
  detail: Record<string, unknown>;
}

export interface Suspect {
  service: string;
  score: number;
  blame: number;
  reasons: string[];
  error_lines: number;
  traces_blamed: number;
  own_errors: number;
  max_self_ms: number;
  avg_self_ms: number;
  verdict: string;
}

export interface Diagnosis {
  root_cause_service: string;
  confidence: number;
  summary: string;
  evidence: string[];
  blast_radius: {
    root?: string;
    affected_services?: string[];
    all_impacted?: string[];
    endpoints?: string[];
    affected_users_pct?: number;
    explanation?: string;
  };
  fixes: FixSuggestion[];
  caveats?: string[];
  source: string;
  suspects?: Suspect[];
  duration_ms?: number;
  time_since_failure_s?: number;
  confidence_source?: string;
  confidence_factors?: Record<string, number>;
  confidence_heuristic?: number;
  confidence_llm?: number | null;
  citations?: Record<string, Citation>;
  rejected_claims?: string[];
  loudest?: { service: string | null; error_lines: number };
}

export interface Stats {
  last_diagnosis: {
    session_id: string;
    root: string;
    duration_ms: number;
    time_since_failure_s: number | null;
    confidence: number;
  } | null;
  open_incidents: number;
  sessions: number;
}

export interface TraceResponse {
  trace_id: string;
  services: string[];
  lines: LogLine[];
}

export interface LlmModel {
  id: string;
  name: string;
  type: string;
}

export interface LlmConfig {
  base_url: string;
  model: string;
  has_key: boolean;
  key_hint: string | null;
  env_base_url: string;
  env_model: string;
  live: boolean;
}

export interface LlmPing {
  ok: boolean;
  base_url: string;
  models: LlmModel[];
  count?: number;
  error?: string;
}
