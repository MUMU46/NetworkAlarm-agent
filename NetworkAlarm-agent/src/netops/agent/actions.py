from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from netops.knowledge.schemas import TextRef
from netops.knowledge.service import SOPRef


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SOPStepRef(StrictModel):
    ref: SOPRef | str
    step_id: str | None = Field(
        default=None, description="已知的 SOP 节点 ID；引用整个 SOP 时为 null，不得猜节点。"
    )

    @model_validator(mode="before")
    @classmethod
    def accept_whole_sop_identity(cls, value):
        # A whole-SOP identity is unambiguous. Never invent a missing step ID.
        if isinstance(value, SOPRef):
            return {"ref": value}
        if isinstance(value, dict) and set(value) == set(SOPRef.model_fields):
            return {"ref": value}
        return value


class PlanStep(StrictModel):
    id: str
    objective: str
    action_type: Literal["CALL_TOOL", "RETRIEVE", "ASK_HUMAN"]
    dependencies: list[str] = Field(default_factory=list)
    status: Literal["PENDING", "RUNNING", "WAITING", "DONE", "BLOCKED", "SUPERSEDED"] = Field(
        default="PENDING",
        description="程序维护的执行状态。新步骤必须为 PENDING；不得提前设为 RUNNING、WAITING 或 DONE。",
    )
    target_hypothesis_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(
        default_factory=list,
        description="只能填写上下文 evidence[].id，不能填报告原文、判断或步骤名；没有证据时填 []。",
    )
    sop_ref: SOPStepRef | None = None


class HypothesisUpdate(StrictModel):
    id: str
    cause: str
    target_entity: str = Field(
        description="必须严格等于当前 target.device_id，不能填设备/端口组合、链路名或其他设备。端口在工具 arguments.port 中填写。"
    )
    supporting_evidence: list[str] = Field(
        default_factory=list,
        description="仅允许当前 evidence[].id；报障原文不是证据 ID。没有已获取证据时必须 []。",
    )
    contradicting_evidence: list[str] = Field(
        default_factory=list, description="仅允许当前 evidence[].id；没有反证时填 []。"
    )
    missing_observations: list[str] = Field(default_factory=list)
    sop_refs: list[SOPStepRef] = Field(default_factory=list)


class ToolAction(StrictModel):
    kind: Literal["CALL_TOOL"]
    step_id: str
    tool_name: str
    arguments: dict
    sop_ref: SOPStepRef | None = None
    refresh_reason: str | None = Field(default=None, max_length=500)


class RetrieveAction(StrictModel):
    kind: Literal["RETRIEVE"]
    step_id: str | None = None
    query: str
    knowledge_kind: Literal["sop", "text", "reference"] = "sop"
    sop_ref: SOPStepRef | None = None
    reference: str | None = None
    text_ref: TextRef | str | None = None


class HumanAction(StrictModel):
    kind: Literal["ASK_HUMAN"]
    step_id: str
    target_ref: str = Field(description="必须严格等于当前 target.device_id；不要拼接 /端口。")
    instructions: str
    expected_fields: list[str]
    sop_ref: SOPStepRef | None = None


class FinalizeAction(StrictModel):
    kind: Literal["FINALIZE"]
    conclusion_draft: str
    evidence_ids: list[str] = Field(description="引用实际获得的 evidence[].id，不能填报障描述或自造 ID。")
    repair_plan: list[str]


class EscalateAction(StrictModel):
    kind: Literal["ESCALATE"]
    reason: str
    missing_observations: list[str]


class BatchToolAction(StrictModel):
    kind: Literal["BATCH_TOOLS"]
    calls: list[ToolAction] = Field(min_length=1, max_length=3)


Action = Annotated[
    ToolAction | BatchToolAction | RetrieveAction | HumanAction | FinalizeAction | EscalateAction, Field(discriminator="kind")
]


class Decision(StrictModel):
    hypothesis_updates: list[HypothesisUpdate] = Field(default_factory=list)
    plan_update: "PlanChanges | list[PlanStep] | None" = None
    action: Action


class PlanChanges(StrictModel):
    upsert: list[PlanStep] = Field(default_factory=list, max_length=6)
    supersede: list[str] = Field(default_factory=list, max_length=6)


Decision.model_rebuild()


class PendingObservation(StrictModel):
    request_id: str
    step_id: str
    target_ref: str
    instructions: str
    expected_fields: list[str]
    sop_ref: SOPStepRef | None = None
