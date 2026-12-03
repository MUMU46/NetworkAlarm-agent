"""One clock/semantic policy for context, tool reuse and report gates."""

from datetime import UTC, datetime

POLICY = "evidence-v2"
TOOL_TTLS = {
    "query_alarms": 120,
    "query_optical_power": 120,
    "query_device_status": 120,
    "query_config": 600,
    "query_topology": 900,
    "query_performance": 120,
    "field_observation": 1800,
}


def utc(value):
    try:
        result = datetime.fromisoformat(value) if isinstance(value, str) else value
        return result.astimezone(UTC) if result and result.tzinfo else None
    except (ValueError, TypeError):
        return None


def freshness(e, now=None):
    now = now or datetime.now(UTC)
    if e.get("verification_status") == "INVALID" or e.get("value", {}).get("invalidated_by"):
        return "STALE"
    # Older rows used submission time in the outer timestamp. Never promote it.
    if e.get("source_type") == "human" and e.get("value", {}).get("time_status") == "UNKNOWN":
        return "UNKNOWN"
    observed, expiry = utc(e.get("observed_at")), utc(e.get("valid_until"))
    if not observed or not expiry or observed > now:
        return "UNKNOWN"
    return "FRESH" if expiry >= now else "STALE"


def scope(e):
    v = e["value"]
    return (
        e.get("entity_id"),
        v.get("_query", {}).get("port"),
        e["observation_type"],
        v.get("location", "device_port" if e.get("source_type") == "tool" else "UNKNOWN"),
        v.get("direction", "UNKNOWN"),
    )


def conflicts(evidence):
    """Only explicit conflicting observations at the same known instant/scope.

    Do not invent tolerances, compare ODF with NMS, or confuse change with conflict.
    """
    result = []
    for i, left in enumerate(evidence):
        if left["value"].get("conflicts"):
            result.append({"evidence_ids": [left["id"]], "reason": "explicit_conflict"})
        for right in evidence[i + 1 :]:
            if scope(left) != scope(right) or not utc(left.get("observed_at")):
                continue
            if utc(left.get("observed_at")) != utc(right.get("observed_at")):
                continue
            keys = {"rx_dbm", "tx_dbm", "laser", "local_rx_dbm", "peer_tx_dbm", "connector_checked"}
            different = sorted(
                k
                for k in keys
                if k in left["value"] and k in right["value"] and left["value"][k] != right["value"][k]
            )
            if different:
                result.append(
                    {
                        "evidence_ids": [left["id"], right["id"]],
                        "fields": different,
                        "reason": "same_scope_and_time",
                    }
                )
    return result


def reusable(e, name, arguments, now=None):
    return (
        e.get("source_type") == "tool"
        and e["observation_type"] == name
        and e["value"].get("_query") == arguments
        and freshness(e, now) == "FRESH"
    )


def allowed_targets(target, evidence, now=None):
    allowed = {(target["device_id"], target["port"])}
    # Expand only through fresh topology actually queried at an already authorized
    # endpoint. Other ports need explicit mappings returned by that verified device.
    changed = True
    while changed:
        before = len(allowed)
        for e in evidence:
            if e["observation_type"] != "query_topology" or freshness(e, now) != "FRESH":
                continue
            q = e["value"].get("_query", {})
            endpoint = (e["entity_id"], q.get("port", target["port"]))
            if endpoint not in allowed:
                continue
            for link in e["value"].get("links", []):
                a, b = (link["a"], link["a_port"]), (link["b"], link["b_port"])
                if e["entity_id"] in {a[0], b[0]}:
                    allowed.update((a, b))
        changed = before != len(allowed)
    return allowed
