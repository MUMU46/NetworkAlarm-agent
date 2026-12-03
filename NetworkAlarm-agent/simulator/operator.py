"""Test-only deterministic operator; no Runtime, model or knowledge-store integration."""

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

from netops.config import ROOT


def respond(pending, profile, *, unavailable=False, now=None):
    """Return only supported measurements explicitly requested by field/type/location."""
    now = now or datetime.now(UTC)
    expected = pending.get("expected_fields", [])
    instruction = pending.get("instructions", "")
    text = " ".join(expected) + " " + instruction
    lowered = text.lower()
    selected = []
    fields = [f for f in expected if not re.search(r"可选|optional", f, re.I)]
    field_text = " ".join(fields).lower()
    positive = "；".join(
        clause
        for clause in re.split("[；。;，,\n]", instruction.lower())
        if not re.search("无需|不要|不需要|不测|未要求|未检查|若做|如果做", clause)
    )
    patterns = {
        "connector": r"connector|连接器|端面|法兰",
        "otdr": r"otdr|断点",
        "loss": r"insertion.loss|插损|衰耗实测",
        "module_check": r"module.inspection|模块自检|光模块检查",
        "fan": r"fan|风扇",
    }
    rx = r"(?:^|[_\W])rx(?:[_\W]|$)|接收|收光"
    tx = r"(?:^|[_\W])tx(?:[_\W]|$)|发送|发光"
    # Prefer directions explicitly named by expected_fields. Chinese/generic
    # fields fall back to positive instructions, not unrelated optional fields.
    directional_fields = bool(re.search(rx, field_text) or re.search(tx, field_text))
    direction_text = field_text if directional_fields else positive
    target = pending.get("target_ref")
    explicit_entities = set(re.findall(r"ro\d+", field_text))
    for m in profile:
        key = m["id"]
        explicit = re.findall(r"(ro\d+)[ /_](p\d+)", lowered)
        ports = {port for dev, port in explicit if dev == m["entity_id"].lower()}
        if ports and m["port"].lower() not in ports:
            continue
        if unavailable:
            continue
        if m["observation_type"] == "optical_power":
            if not re.search(r"odf|配线架", lowered):
                continue
            pattern = rx if m.get("direction") == "receive" else tx
            if not re.search(pattern, direction_text):
                continue
            if explicit_entities and m["entity_id"].lower() not in explicit_entities:
                continue
            if (
                key.startswith("local_rx")
                and re.search(r"peer|对端|对站", direction_text)
                and not re.search(r"local|本端|本侧", direction_text)
            ):
                continue
            if (
                key == "peer_tx"
                and re.search(r"local|本端|本侧", direction_text)
                and not re.search(r"peer|对端|对站", direction_text)
            ):
                continue
            # A target-relative generic RX field must refer to the pending object.
            if key.startswith("local_rx") and target and m["entity_id"] != target:
                continue
            selected.append(m)
        else:
            pattern = patterns.get(key)
            if pattern and (re.search(pattern, field_text) or re.search(pattern, positive)):
                selected.append(m)
    lines = []
    for m in selected:
        stamp = (now - timedelta(seconds=m.get("age_seconds", 0))).isoformat(timespec="seconds")
        location = m["location"]
        value = m["value"]
        key = m["id"]
        side = "本侧" if key.startswith("local_rx") else "对站" if key == "peer_tx" else ""
        direction = (
            "接收"
            if m.get("direction") == "receive"
            else "发送"
            if m.get("direction") == "transmit"
            else m["observation_type"]
        )
        if key == "otdr":
            description = f"OTDR 从{value['start']}向{value['toward']}，{value['break_km']}公里处异常终止，总长{value['length_km']}公里，波长{value['wavelength_nm']}nm"
        elif key == "connector":
            description = f"连接器检查{value}"
        elif key == "module_check":
            description = f"本端模块自检：{value}"
        elif key == "fan":
            description = f"风扇检查：{value}"
        else:
            description = f"{side}{location}{direction}实测 {value}{' ' + m['unit'] if m.get('unit') else ''}"
        lines.append(f"{m['entity_id']}/{m['port']} {description}；模拟现场测量时间 {stamp}")
    if not lines:
        lines = ["所请求项目尚未检查或无法测量，当前没有可提供的实测数据。"]
    else:
        lines.append("其他所请求但未列出的项目未检查或无法测量，未提供数值。")
    return {
        "content": "；".join(lines),
        "delivered_ids": [m["id"] for m in selected],
        "source": "TEST_OPERATOR_SIMULATOR",
        "requested_fields": expected,
    }


def load_profile(profile_id, path: Path | None = None):
    path = path or ROOT / "evals/operator-observations.json"
    return json.loads(path.read_text())["profiles"][profile_id]
