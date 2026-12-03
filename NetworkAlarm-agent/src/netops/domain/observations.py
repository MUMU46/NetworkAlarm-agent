"""Bounded natural-language field extraction with source spans and explicit unknowns.

No model inference is promoted to a measurement. Pending requests disambiguate
relative endpoint names, but never supply numbers, units or measurement location.
"""

import re
from datetime import datetime

NUMBER_UNIT = re.compile(
    r"(?P<number>[+\-−－负]?\s*\d+(?:\.\d+)?)\s*(?P<unit>dBm|毫瓦分贝|km|公里|千米)(?![A-Za-z])", re.I
)
UNCERTAIN = re.compile(
    r"可能|大概|大约|左右|好像|似乎|估计|应该|不确定|记不清|未测|没测|未实测|未检测|未确认|假设|例如|示例|不知道|无法|历史|上次|昨天|前天|昨日|之前|听说|据说|不是|并非|未见|无断点"
)
LOCAL = re.compile(r"本端|本侧|本站|本地|这边|我这边")
PEER = re.compile(r"对端|远端|对侧|对站|那边")
ODF = re.compile(r"ODF|光纤配线架", re.I)
PORT = re.compile(r"网管|设备端口|机盘端口|模块读数|模块接收|模块发送", re.I)
RX = re.compile(r"接收|收光|收侧|接收侧|\bRX\b", re.I)
TX = re.compile(r"发送|发光|发侧|发送侧|\bTX\b", re.I)


def extract_feedback(content, target, *, pending=None, peer=None, observed_at=None):
    if not observed_at:
        absolute = re.search(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})", content)
        if absolute:
            try:
                observed_at = datetime.fromisoformat(absolute[0].replace("Z", "+00:00")).isoformat()
            except ValueError:
                pass
    target = {"device_id": target} if isinstance(target, str) else target
    values = {
        "raw_text": content,
        "target": target["device_id"],
        "location": "UNKNOWN",
        "direction": "UNKNOWN",
        "observations": [],
        "conflicts": [],
        "request_id": (pending or {}).get("request_id"),
        "observed_at": observed_at,
        "time_status": "PROVIDED" if observed_at else "UNKNOWN",
        "extraction_method": "grounded_rules_v2",
    }
    # Explicit absolute times are retained as text, not assigned an invented date/zone.
    time_match = re.search(
        r"(?:\d{4}[-年/]\d{1,2}[-月/]\d{1,2}日?\s*)?(?:今天|昨日|昨天|刚才)?\s*\d{1,2}[:：]\d{2}(?::\d{2})?",
        content,
    )
    if time_match:
        values["time_text"] = time_match[0].strip()
    candidates = {"local_rx_dbm": [], "peer_tx_dbm": [], "otdr_break_km": []}
    # Semicolons/full stops end a scope. Commas may continue an explicit endpoint
    # and location, but an endpoint change resets location (ODF never spreads).
    for sentence in re.finditer(r"[^。；;\n]+", content):
        entity = port = location = role = None
        uncertain_prefix = False
        for part in re.finditer(r"[^，,]+", sentence[0]):
            segment = part[0]
            if UNCERTAIN.search(segment) and not NUMBER_UNIT.search(segment):
                uncertain_prefix = True
            start = sentence.start() + part.start()
            explicit_ids = re.findall(r"(?<![A-Za-z0-9_])[A-Za-z]+\d+(?![A-Za-z0-9_])", segment)
            explicit_entity = next((x for x in explicit_ids if not re.fullmatch(r"P\d+", x, re.I)), None)
            new_role = "peer" if PEER.search(segment) else "local" if LOCAL.search(segment) else None
            if explicit_entity or new_role:
                entity, port, location = None, None, None
                role = new_role
                if explicit_entity:
                    entity = explicit_entity
                    role = (
                        "local"
                        if entity == target["device_id"]
                        else "peer"
                        if peer and entity == peer.get("device_id")
                        else None
                    )
                elif role == "local":
                    entity = target["device_id"]
                elif peer:
                    entity = peer.get("device_id")
            pm = re.search(r"(?<![A-Za-z0-9_])P\d+(?![A-Za-z0-9_])", segment, re.I)
            if pm:
                port = pm[0]
            if ODF.search(segment):
                location = "ODF"
            if PORT.search(segment):
                location = "device_port"  # explicit NMS/port source always wins
            inferred = False
            if not role and not explicit_entity and pending and location == "ODF":
                expected = pending.get("expected_fields", [])
                if RX.search(segment) and "local_rx_dbm" in expected:
                    role, entity, inferred = "local", target["device_id"], True
                elif TX.search(segment) and "peer_tx_dbm" in expected:
                    role, entity, inferred = "peer", (peer or {}).get("device_id"), True
            # Bounded categorical field observations for the expanded simulator.
            # Preserve explicit objects and source spans; never infer a device from a cause.
            for field, kind, pattern in [
                ("fan_status", "fan_inspection", r"风扇(?:检查)?[^，；。]{0,8}(停转|故障|正常)"),
                ("module_self_test", "module_inspection", r"模块自检[^，；。]{0,10}(失败|正常)"),
            ]:
                qualitative = re.search(pattern, segment)
                if qualitative:
                    status = (
                        "OBSERVED"
                        if entity and not uncertain_prefix and not UNCERTAIN.search(segment)
                        else "UNKNOWN"
                    )
                    values["observations"].append(
                        {
                            "entity_id": entity,
                            "port": port,
                            "location": "cabinet" if field == "fan_status" else "device_port",
                            "observation_type": kind,
                            "value": qualitative[1] if status == "OBSERVED" else None,
                            "unit": None,
                            "status": status,
                            "source_quote": segment,
                            "source_span": [start, start + len(segment)],
                            "observed_at": observed_at,
                            "source": "user_message",
                        }
                    )
                    if status == "OBSERVED" and entity == target["device_id"]:
                        values[field] = qualitative[1]
            for match in NUMBER_UNIT.finditer(segment):
                number = float(
                    re.sub(r"\s", "", match["number"]).replace("−", "-").replace("－", "-").replace("负", "-")
                )
                unit = "dBm" if match["unit"].lower() == "dbm" or match["unit"] == "毫瓦分贝" else "km"
                direction = (
                    "receive" if RX.search(segment) else "transmit" if TX.search(segment) else "UNKNOWN"
                )
                # Both directions in a single clause cannot bind a number safely.
                ambiguous = bool(RX.search(segment) and TX.search(segment))
                ranged = bool(re.search(r"\d\s*(?:~|～|至|到|—)\s*[-−－负]?\d", segment))
                status = (
                    "UNKNOWN"
                    if uncertain_prefix or UNCERTAIN.search(segment) or ambiguous or ranged
                    else "OBSERVED"
                )
                comparator = re.search(r"([<>≤≥]|低于|超过)\s*$", segment[: match.start()])
                if comparator and status == "OBSERVED":
                    status = "BOUND"
                if (unit == "dBm" and not -100 <= number <= 30) or (unit == "km" and number < 0):
                    status = "UNKNOWN"
                item = {
                    "entity_id": entity,
                    "port": port,
                    "endpoint_role": role or "UNKNOWN",
                    "entity_basis": "pending_observation"
                    if inferred
                    else "explicit_or_relative_endpoint"
                    if entity
                    else "UNKNOWN",
                    "location": location or "UNKNOWN",
                    "observation_type": "optical_power" if unit == "dBm" else "distance",
                    "direction": direction,
                    "value": number,
                    "unit": unit,
                    "status": status,
                    "operator": comparator[1] if comparator else "=",
                    "source_quote": segment,
                    "source_span": [start, start + len(segment)],
                    "observed_at": observed_at,
                    "time_text": values.get("time_text"),
                    "source": "user_message",
                }
                values["observations"].append(item)
                if status != "OBSERVED":
                    continue
                if unit == "dBm" and location == "ODF":
                    if (
                        role == "local"
                        and direction == "receive"
                        and entity == target["device_id"]
                        and (not port or port == target.get("port"))
                    ):
                        candidates["local_rx_dbm"].append(number)
                    elif (
                        role == "peer"
                        and direction == "transmit"
                        and (not peer or not port or port == peer.get("port"))
                    ):
                        candidates["peer_tx_dbm"].append(number)
                if (
                    unit == "km"
                    and re.search(r"OTDR", segment, re.I)
                    and re.search(r"异常终止|断点|中断|断纤", segment)
                ):
                    candidates["otdr_break_km"].append(number)
    for key, numbers in candidates.items():
        if re.search(
            r"(?:以上|上述|这些|这组|刚说的).{0,12}(?:示例|假设|没测|未测|非实测)|(?:只是|仅是).{0,8}(?:示例|假设)",
            content,
        ):
            for item in values["observations"]:
                item["status"] = "UNKNOWN"
            continue
        distinct = set(numbers)
        if len(distinct) == 1:
            values[key] = numbers[0]
        elif distinct:
            values["conflicts"].append(key)
    connector_normal = bool(
        re.search(r"(?:连接器|接头|跳纤).{0,12}(?:检查正常|检查过.{0,5}正常|无异常|没有异常)", content)
    ) and not bool(re.search(r"(?:连接器|接头|跳纤).{0,12}(?:未|没|不确定)", content))
    values["connector_checked"] = True if connector_normal else None
    if any(x["location"] == "ODF" for x in values["observations"]):
        values["location"] = "ODF"
    values["unknown_fields"] = [k for k in ("local_rx_dbm", "peer_tx_dbm") if k not in values]
    return values


def feedback_has_requested_observation(value, expected_fields):
    """A message saying no measurement was made does not complete a field check."""
    if value.get("conflicts"):
        return False
    if (
        not any(o.get("status") == "OBSERVED" for o in value.get("observations", []))
        and value.get("connector_checked") is None
    ):
        return False
    known = {
        "local_rx_dbm",
        "peer_tx_dbm",
        "connector_checked",
        "otdr_break_km",
        "fan_status",
        "module_self_test",
    }
    for field in expected_fields:
        if re.search(r"可选|optional", field, re.I):
            continue
        key = field.lower()
        if key not in known:
            key = (
                "local_rx_dbm"
                if re.search(r"local.*rx|ro002.*rx", key)
                else "peer_tx_dbm"
                if re.search(r"peer.*tx|ro00[13].*tx", key)
                else "connector_checked"
                if "connector" in key
                else "fan_status"
                if "fan" in key
                else "module_self_test"
                if "module" in key and "test" in key
                else "observed_at"
                if re.search(r"measurement_time|observed_at", key)
                else None
            )
        if key is None or value.get(key) is None:
            return False
    return True
