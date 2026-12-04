export type Session = {
  id: string;
  title: string;
  run_id: string;
  status: string;
  model_mode: string;
  created_at: string;
};
export type Message = {
  id: string;
  role: string;
  kind: string;
  content: string;
  created_at: string;
  details: Record<string, unknown>;
};
export type Evidence = {
  id: string;
  source_type: string;
  source_ref: string;
  observation_type: string;
  entity_id: string;
  observed_at: string;
  valid_until: string;
  freshness?: "FRESH" | "STALE" | "UNKNOWN";
  measurement_time?: string | null;
  value: Record<string, unknown>;
};
export type PlanStep = {
  id: string;
  objective: string;
  status: string;
  evidence_ids: string[];
};
export type Hypothesis = {
  id: string;
  cause: string;
  status: string;
  supporting_evidence: string[];
};
export type Report = {
  id: string;
  outcome: string;
  content: {
    summary: string;
    model_draft?: string | null;
    program_indications?: Record<string, unknown>[];
    model_repair_suggestions?: string[];
    termination?: { code: string; detail: string } | null;
    repair_plan: string[];
    prerequisites: string[];
    risks: string[];
    rollback: string[];
    verification: string[];
    limitations: string[];
    evidence: Evidence[];
  };
};
export type Run = {
  id: string;
  status: string;
  incident_status: string;
  model_mode: string;
  model_name?: string;
  error_code: string | null;
  target: { device_id: string; port: string; model?: string };
  plan: PlanStep[];
  plan_version: number;
  text_knowledge_refs?: {parent_id: string; library: string; source_path: string; index_version: string; child_ids: string[]}[];
  hypotheses: Hypothesis[];
  evidence: Evidence[];
  pending_observation: {
    request_id: string;
    instructions: string;
    expected_fields: string[];
  } | null;
  report: Report | null;
  budget: { decisions?: number; actions?: number };
  model_usage?: {
    calls: number;
    prompt_tokens: number;
    completion_tokens: number;
    latency_ms: number;
    usage_missing_calls: number;
  };
  execution?: {
    logical_decisions?: number;
    tool_latency_ms?: number;
    accepted_decisions: number;
    rejected_decisions: number;
    tool_calls: number;
    recent_events: {
      seq: number;
      kind: string;
      detail: string;
      created_at: string;
    }[];
  };
};
export type Scenario = {
  id: string;
  label: string;
  device_id: string;
  port: string;
};
export async function api<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(
    `/api${path}`,
    body === undefined
      ? undefined
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(
      typeof error.detail === "string"
        ? error.detail
        : `请求失败 (${res.status})`,
    );
  }
  return res.json();
}
