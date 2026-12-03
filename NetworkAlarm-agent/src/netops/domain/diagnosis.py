"""Arithmetic, explicit model reports, and isolated legacy Fake-demo hints."""

from datetime import UTC, datetime

from netops.domain.evidence import freshness, utc
from netops.domain.observations import extract_feedback


def numeric_comparisons(evidence):
    """Arithmetic only, with provenance. No scenario ID, cause or next action."""
    results = []
    for e in evidence:
        if not fresh(e) or e["observation_type"] != "query_config":
            continue
        values = e["value"]
        left, right = values.get("loss_threshold_dbm"), values.get("approved_threshold_dbm")
        if type(left) not in {int, float} or type(right) not in {int, float}:
            continue
        results.append(
            {
                "source_evidence_id": e["id"],
                "entity_id": e["entity_id"],
                "left_field": "loss_threshold_dbm",
                "left_value": left,
                "right_field": "approved_threshold_dbm",
                "right_value": right,
                "unit": "dBm",
                "relation": "GREATER_THAN" if left > right else "LESS_THAN" if left < right else "EQUAL",
                "left_minus_right_db": left - right,
            }
        )
    return results


def fresh(evidence):
    if evidence.get("observed_at") is not None:
        return freshness(evidence) == "FRESH"
    # Legacy deterministic fixtures lack measurement timestamps. Production rows do not.
    if evidence.get("source_type") == "human" and evidence.get("value", {}).get("time_status") == "UNKNOWN":
        return False
    value = evidence["valid_until"]
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value >= datetime.now(UTC) and evidence["verification_status"] != "INVALID"


def parse_field_feedback(content, target, **context):
    return extract_feedback(content, target, **context)


def findings(evidence, target):
    """Legacy Fake-demo hints ONLY. Fixed -30/-5 cutoffs are not production rules."""
    # Unknown-time human reports can suggest a hypothesis, never a current fact
    # or CONFIRMED result. They remain explicitly time-unknown in context/report.
    valid = [
        e
        for e in evidence
        if fresh(e)
        or (
            e.get("source_type") == "human"
            and freshness(e) == "UNKNOWN"
            and e.get("verification_status") != "INVALID"
            and utc(e["valid_until"])
            and utc(e["valid_until"]) >= datetime.now(UTC)
        )
    ]
    human = [
        e
        for e in valid
        if e["source_type"] == "human"
        and e["entity_id"] == target["device_id"]
        and e["value"].get("location") == "ODF"
    ]
    power = [
        e
        for e in valid
        if e["observation_type"] == "query_optical_power" and e["entity_id"] == target["device_id"]
    ]
    config = [
        e for e in valid if e["observation_type"] == "query_config" and e["entity_id"] == target["device_id"]
    ]
    # A refreshed response supersedes the older reading for the same scope.
    config = config[-1:]
    indications = []
    conflicting_fields = {
        field
        for field in ("local_rx_dbm", "peer_tx_dbm")
        if len({h["value"][field] for h in human if field in h["value"]}) > 1
    }
    for cfg in config:
        v = cfg["value"]
        if v.get("loss_threshold_dbm", -100) > v.get("approved_threshold_dbm", 100):
            indications.append(
                {
                    "cause": "收无光门限设置过高",
                    "evidence_ids": [cfg["id"]],
                    "status": "SUPPORTED",
                    "recommendation": "由授权工程师核对设计门限，审批后调整配置；保留原配置以便回滚。",
                }
            )
    for h in human:
        v = h["value"]
        if conflicting_fields or v.get("conflicts") or "local_rx_dbm" not in v or "peer_tx_dbm" not in v:
            continue
        if v["local_rx_dbm"] < -30 and v["peer_tx_dbm"] >= -5:
            indications.append(
                {
                    "cause": "线路光纤中断或严重劣化",
                    "evidence_ids": [h["id"]] + [p["id"] for p in power],
                    "status": "SUPPORTED",
                    "recommendation": "联系线路工程人员，结合路由与 OTDR 双向复测定位损伤，再审批抢修；先检查连接器和跳纤。",
                }
            )
        elif v["peer_tx_dbm"] < -30:
            indications.append(
                {
                    "cause": "对端发送链路或光模块异常",
                    "evidence_ids": [h["id"]],
                    "status": "SUPPORTED",
                    "recommendation": "核对对端激光器状态与发送失效告警，由授权人员复测并安排光模块或机盘检查。",
                }
            )
    return indications


def build_report(state, evidence, knowledge, reason=None):
    demo = state["model_mode"] == "fake"
    indications = findings(evidence, state["target"]) if demo else []
    model_draft = (state.get("action") or {}).get("conclusion_draft")
    finalized = (state.get("action") or {}).get("kind") == "FINALIZE"
    termination = state.get("termination") or {}
    outcome = (
        ("SUSPECTED" if indications else "INCONCLUSIVE")
        if demo
        else (
            "ESCALATED"
            if termination.get("code") == "MODEL_ESCALATION"
            else "SUSPECTED"
            if finalized and model_draft
            else "INCONCLUSIVE"
        )
    )
    # Program arithmetic never substitutes a model answer or confirms a cause.
    return {
        "outcome": outcome,
        "assessment_source": "FAKE_DEMO_RULES" if demo else "MODEL_DRAFT_UNREVIEWED",
        "program_indications": numeric_comparisons(evidence),
        "model_mode": state["model_mode"],
        "summary": "; ".join(i["cause"] for i in indications)
        or reason
        or model_draft
        or "现有证据不足，需补充观测或升级人工处理。",
        "model_draft": model_draft,
        "model_repair_suggestions": (state.get("action") or {}).get("repair_plan", []),
        "termination": state.get("termination"),
        "numeric_comparisons": numeric_comparisons(evidence),
        "root_causes": indications if demo else [],
        "hypotheses": state["hypotheses"],
        "evidence": evidence,
        "knowledge_refs": state["knowledge_refs"],
        "repair_plan": [i["recommendation"] for i in indications]
        or ["携带设备、端口、告警和已有观测交领域工程师复核。"],
        "prerequisites": ["确认维护授权、业务影响和操作窗口；现场检测遵守光纤激光安全要求。"],
        "risks": ["断纤检测、更换光模块或光缆抢修可能中断业务；当前仅提供建议，未执行维修。"],
        "rollback": ["配置调整前导出原配置；硬件变更保留原件和接线记录，由授权人员制定回退方案。"],
        "verification": list(
            dict.fromkeys(
                x for ref in state["knowledge_refs"] for x in knowledge.get_sop(ref).get("verification", [])
            )
        )
        or ["复查告警、双端光功率与业务性能，持续观察是否复发。"],
        "limitations": [
            "模型草案与程序数值比较分别展示；真实模式不使用固定功率阈值生成根因，未进行确认。",
            "旧 Fake 演示的固定阈值提示仅用于兼容工程测试，不是领域金标准。",
            "现场测量时间未提供时保留 UNKNOWN；证据有效期按接收时间计算，不能证明测量发生于此时。",
            "网管端口功率不能替代 ODF 实测；未验证实际恢复，Incident 不标记 RESOLVED。",
        ],
        "missing_observations": ["修复后告警与业务恢复验证"],
        "incident_resolved": False,
    }
