"""Data-driven read-only NMS. Runtime never reads evaluator answers or operator data."""

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from simulator.schema import Network, Scenario, apply_changes

DATA = Path(__file__).parent / "data"


@lru_cache
def catalog():
    entries = [
        Scenario.model_validate(s).model_dump()
        for s in json.loads((DATA / "scenarios.json").read_text())["scenarios"]
    ]
    if len({s["id"] for s in entries}) != len(entries):
        raise ValueError("Duplicate scenario IDs")
    return {s["id"]: s for s in entries}


def scenarios():
    return [{"id": s["id"], "label": s["label"], **s["target"]} for s in catalog().values()]


def seed(scenario):
    entry = catalog()[scenario]
    networks = json.loads((DATA / "topologies.json").read_text())["topologies"]
    network = Network.model_validate(networks[entry["topology_id"]]).model_dump()
    apply_changes(network, deepcopy(entry["overrides"]))
    if scenario in {"fiber", "module", "config"}:
        # Original v1 shape retained for legacy snapshots and deterministic fixtures.
        for device in network["devices"].values():
            port = device.pop("ports")["P1"]
            device.pop("reachable")
            device.update(
                port="P1",
                alarms=[a["code"] for a in port["alarms"]],
                power=port["power"],
                config=port["config"],
            )
        network["links"] = network["links"][:1]
        network["devices"] = {k: v for k, v in network["devices"].items() if k in {"RO001", "RO002"}}
        return {"version": "sim-v1", **network}
    return {
        "version": "sim-v2",
        **network,
        "epoch": datetime.now(UTC).isoformat(),
        "transitions": deepcopy(entry["transitions"]),
    }


class NetworkEnvironment:
    def __init__(self, state):
        self.state = deepcopy(state)

    async def query(self, name, arguments, *, at_seconds=None):
        state = deepcopy(self.state)
        now = datetime.now(UTC)
        epoch = datetime.fromisoformat(state["epoch"]) if state.get("epoch") else now
        elapsed = (now - epoch).total_seconds() if at_seconds is None else at_seconds
        for transition in sorted(state.get("transitions", []), key=lambda t: t["at_seconds"]):
            if transition["at_seconds"] <= elapsed:
                apply_changes(state, transition["changes"])
        device_id, port_id = arguments["device_id"], arguments["port"]
        device = state["devices"].get(device_id)
        port = (
            (device.get("ports", {}).get(port_id) or (device if device.get("port") == port_id else None))
            if device
            else None
        )
        if port is None:
            return {"status": "NO_DATA", "error": "Device or port not found"}
        if not device["managed"] or not device.get("reachable", True):
            return {"status": "UNAVAILABLE", "error": "Device unmanaged or unreachable"}
        if name in port.get("unavailable", []):
            return {"status": "UNAVAILABLE", "error": "Requested measurement unavailable"}
        if name == "query_alarms":
            alarms = port["alarms"]
            data = {"alarms": [a if isinstance(a, str) else a["code"] for a in alarms]}
            if any(isinstance(a, dict) for a in alarms):
                data["alarm_records"] = [
                    {
                        "code": a["code"],
                        "severity": a["severity"],
                        "entity_id": device_id,
                        "port": port_id,
                        "occurred_at": (epoch - timedelta(seconds=a["age_seconds"])).isoformat(),
                        "correlation_group": a.get("correlation_group"),
                    }
                    for a in alarms
                ]
        elif name == "query_device_status":
            data = {"model": device["model"], "managed": True, "port": port_id}
        elif name == "query_optical_power":
            if port.get("power") is None:
                return {"status": "NO_DATA", "error": "No optical measurement"}
            data = deepcopy(port["power"])
        elif name == "query_config":
            data = deepcopy(port["config"])
        elif name == "query_performance":
            if not port.get("performance"):
                return {"status": "NO_DATA", "error": "No performance measurement"}
            data = {"metrics": deepcopy(port["performance"])}
        elif name == "query_topology":
            data = {"links": [x for x in state["links"] if device_id in {x["a"], x["b"]}]}
        else:
            raise ValueError("Unknown read-only tool")
        # Only sampled metrics are cached. Current alarms/config must not be
        # assigned a timestamp predating their own alarm occurrence records.
        if port.get("sample_age_seconds") and name in {"query_optical_power", "query_performance"}:
            data["measurement_time"] = (epoch - timedelta(seconds=port["sample_age_seconds"])).isoformat()
        return {
            "status": "OK",
            "entity_id": device_id,
            "port": port_id,
            "data": deepcopy(data),
            "source": "simulator:" + state["version"],
        }
