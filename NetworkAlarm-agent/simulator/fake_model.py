"""Explicit scripted demonstration adapter. It is not an autonomous LLM benchmark."""

from netops.agent.actions import Decision
from netops.domain.diagnosis import findings


class FakeModel:
    async def decide(self, context, *, run_id=None):
        target = context["target"]
        evidence = [e for e in context["evidence"] if e["fresh"] or (e["source_type"] == "human" and e.get("freshness") == "UNKNOWN")]
        done = {(e["observation_type"], e["entity_id"]) for e in evidence}
        plan = [p for p in context["plan"] if p["status"] not in {"DONE", "SUPERSEDED"}]
        # Chooses missing measurements from visible state; no scenario/gold access.
        for tool, device in [
            ("query_device_status", target["device_id"]),
            ("query_alarms", target["device_id"]),
            ("query_topology", target["device_id"]),
            ("query_config", target["device_id"]),
            ("query_optical_power", target["device_id"]),
        ]:
            if (tool, device) not in done:
                return self.tool(plan, tool, device, target["port"])
        if not context["knowledge_refs"]:
            codes = [
                a
                for e in evidence
                if e["observation_type"] == "query_alarms"
                for a in e["value"].get("alarms", [])
            ]
            return Decision(action={"kind": "RETRIEVE", "query": " ".join(codes)})
        topology = next(e["value"] for e in evidence if e["observation_type"] == "query_topology")
        link = topology["links"][0]
        peer = link["a"] if link["b"] == target["device_id"] else link["b"]
        for tool in ["query_optical_power", "query_alarms", "query_config"]:
            if (tool, peer) not in done:
                return self.tool(plan, tool, peer, "P1")
        human = [e for e in evidence if e["source_type"] == "human" and not e["value"].get("unknown_fields")]
        if not human:
            ref = next(
                (r for r in context["knowledge_refs"] if "RLOS" in r["sop_id"]), context["knowledge_refs"][0]
            )
            step_id = f"field-{context['budget']['decisions']}"
            view = next((s for s in context["sops"] if s["ref"] == ref), None)
            if view and "expanded_steps" in view and "4-B-1" not in view["expanded_steps"] and ref["library"] == "OTN":
                return Decision(action={"kind": "RETRIEVE", "query": "RLOS", "sop_ref": {"ref": ref, "step_id": "4-B-1"}, "reference": "4-B-1"})
            sop_ref = (
                {"ref": ref, "step_id": "4-B-1"}
                if ref["library"] == "OTN" and "RLOS" in ref["sop_id"]
                else None
            )
            step = {
                "id": step_id,
                "objective": "核实 ODF 实测，区分线路与发送侧异常",
                "action_type": "ASK_HUMAN",
                "sop_ref": sop_ref,
            }
            return Decision(
                plan_update=plan + [step],
                action={
                    "kind": "ASK_HUMAN",
                    "step_id": step_id,
                    "target_ref": target["device_id"],
                    "sop_ref": sop_ref,
                    "instructions": f"【模拟模型请求】请在授权检测条件下检查 {target['device_id']}/{target['port']} 与对端 {peer}/P1。提交本端 ODF 接收、对端 ODF 发送的实测 dBm 值；检查连接器。如需 OTDR，请确认测试方向 RO001→RO002 和总长 64 km。\n反馈格式示例：本端ODF接收 -48 dBm，对端ODF发送 1 dBm，连接器检查正常，OTDR 63.5 km处异常终止。请填写实际检测值。",
                    "expected_fields": [
                        "local_rx_dbm",
                        "peer_tx_dbm",
                        "connector_checked",
                        "otdr_break_km (可选)",
                    ],
                },
            )
        indications = findings(evidence, target)
        return Decision(
            hypothesis_updates=[
                {
                    "id": f"finding-{n}",
                    "cause": f["cause"],
                    "target_entity": target["device_id"],
                    "supporting_evidence": f["evidence_ids"],
                    "sop_refs": context["knowledge_refs"][:1],
                }
                for n, f in enumerate(indications)
            ],
            action={
                "kind": "FINALIZE",
                "conclusion_draft": "模拟策略已收集自动查询和人工观测，提交领域门禁评估。",
                "evidence_ids": [e["id"] for e in evidence],
                "repair_plan": [f["recommendation"] for f in indications]
                or ["请领域工程师复核，补充定位证据。"],
            },
        )

    def tool(self, plan, tool, device, port):
        key = f"{tool}-{device}-{len(plan)}"
        return Decision(
            plan_update=plan
            + [{"id": key, "objective": f"{tool} · {device}/{port}", "action_type": "CALL_TOOL"}],
            action={
                "kind": "CALL_TOOL",
                "step_id": key,
                "tool_name": tool,
                "arguments": {"device_id": device, "port": port},
            },
        )
