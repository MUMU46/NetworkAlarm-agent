from typing import TypedDict


class AgentState(TypedDict, total=False):
    run_id: str
    incident_id: str
    session_id: str
    input_ref: str
    knowledge_version: str
    agent_version: str
    model_mode: str
    planner_strategy: str
    current_goal: str
    target: dict
    hypotheses: list[dict]
    plan: list[dict]
    plan_version: int
    evidence_ids: list[str]
    knowledge_refs: list[dict]
    text_knowledge_refs: list[dict]
    section_refs: list[dict]
    action: dict | None
    result_ref: dict | None
    pending_observation: dict | None
    last_consumed_message_id: str | None
    decision_error: str | None
    rejected_decision: dict | None
    action_history: list[dict]
    active_sop_ref: dict | None
    budget: dict
    outcome: dict | None
    termination: dict | None
