import asyncio
import time
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field

from netops.domain.evidence import allowed_targets, reusable
from simulator.environment import NetworkEnvironment


class QueryArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: str = Field(min_length=1, max_length=80, pattern=r"^[\w.-]+$")
    port: str = Field(min_length=1, max_length=40, pattern=r"^[\w./-]+$")


TOOL_DESCRIPTIONS = {
    "query_alarms": "查询当前设备告警；无数据与无告警分开表示",
    "query_device_status": "查询设备型号和受管状态",
    "query_optical_power": "查询设备端口光功率（不能代替现场 ODF 实测）",
    "query_topology": "查询关联链路、对端及端口映射",
    "query_config": "只读查询光功率门限与激光器配置",
    "query_performance": "只读查询性能指标、单位和统计窗口；无数据不能推断正常",
}


def tool_schemas():
    return [
        {
            "name": name,
            "description": desc,
            "arguments": QueryArguments.model_json_schema(),
            "read_only": True,
        }
        for name, desc in TOOL_DESCRIPTIONS.items()
    ]


def validate_tool(name, arguments):
    if name not in TOOL_DESCRIPTIONS:
        raise ValueError("Unregistered or non-read-only tool")
    return QueryArguments.model_validate(arguments).model_dump()


class ToolGateway:
    def __init__(self, repository, timeout):
        self.repository, self.timeout = repository, timeout

    async def execute(self, state):
        action = state["action"]
        if action.get("kind") == "BATCH_TOOLS":
            # Each child commits independently; replay resumes missing children.
            results = []
            for call in action["calls"]:
                result = await self.execute({**state, "action": call})
                results.append({**result, "action_id": call["action_id"], "step_id": call["step_id"]})
            return {"kind": "batch", "results": results}
        arguments = validate_tool(action["tool_name"], action["arguments"])
        cached = await self.repository.tool_result(state["run_id"], action["action_id"])
        if cached:
            if cached["tool_name"] != action["tool_name"] or cached["arguments"] != arguments:
                raise ValueError("Action id reused with different tool arguments")
            return {"kind": "tool", "id": cached["id"]}
        evidence = await self.repository.evidence(state["run_id"], state["evidence_ids"])
        if (arguments["device_id"], arguments["port"]) not in allowed_targets(state["target"], evidence):
            raise ValueError("Tool target no longer has fresh topology authorization")
        if not action.get("refresh_reason"):
            reuse = next((e for e in reversed(evidence) if reusable(e, action["tool_name"], arguments)), None)
            if reuse:
                await self.repository.audit(
                    state["run_id"],
                    "tool_reused",
                    {"evidence_id": reuse["id"], "action_id": action["action_id"]},
                )
                return {"kind": "tool", "id": reuse["source_ref"]}
        environment = NetworkEnvironment(await self.repository.simulator_state(state["run_id"]))
        started = time.monotonic()
        try:
            async with asyncio.timeout(self.timeout):
                result = await environment.query(action["tool_name"], arguments)
        except TimeoutError:
            result = {"status": "TIMEOUT", "error": "Read-only tool timed out"}
        call = await self.repository.save_tool(state, result, datetime.now(UTC))
        await self.repository.audit(
            state["run_id"],
            "tool_timing",
            {"action_id": action["action_id"], "latency_ms": round((time.monotonic() - started) * 1000, 2)},
        )
        return {"kind": "tool", "id": call["id"]}
