"""Stateful read-only NMS; hidden causes never appear in query results."""

from copy import deepcopy

SCENARIOS = {
    "fiber": {
        "label": "光纤线路异常",
        "rx": -48.0,
        "peer_tx": 1.0,
        "threshold": -30.0,
        "laser": "ON",
        "peer_alarms": [],
    },
    "module": {
        "label": "光模块异常",
        "rx": -48.0,
        "peer_tx": -42.0,
        "threshold": -30.0,
        "laser": "ON",
        "peer_alarms": ["LASER_TF"],
    },
    "config": {
        "label": "门限配置异常",
        "rx": -18.0,
        "peer_tx": 1.0,
        "threshold": -15.0,
        "laser": "ON",
        "peer_alarms": [],
    },
}


def scenarios():
    return [{"id": k, "label": v["label"], "device_id": "RO002", "port": "P1"} for k, v in SCENARIOS.items()]


def seed(scenario):
    p = SCENARIOS[scenario]
    # No scenario name / gold cause in visible state.
    return {
        "version": "sim-v1",
        "devices": {
            "RO002": {
                "model": "FONST 3000 OTN",
                "managed": True,
                "port": "P1",
                "alarms": ["RLOS", "ILS"] if p["rx"] < -30 else ["RLOS"],
                "power": {
                    "rx_dbm": p["rx"],
                    "tx_dbm": 1.0,
                    "location": "device_port",
                    "direction": "receive",
                },
                "config": {
                    "loss_threshold_dbm": p["threshold"],
                    "approved_threshold_dbm": -30.0,
                    "laser": "ON",
                },
            },
            "RO001": {
                "model": "FONST 3000 OTN",
                "managed": True,
                "port": "P1",
                "alarms": p["peer_alarms"],
                "power": {
                    "rx_dbm": -18.0,
                    "tx_dbm": p["peer_tx"],
                    "location": "device_port",
                    "direction": "transmit",
                },
                "config": {"loss_threshold_dbm": -30.0, "approved_threshold_dbm": -30.0, "laser": p["laser"]},
            },
        },
        "links": [
            {"id": "L1", "a": "RO001", "b": "RO002", "a_port": "P1", "b_port": "P1", "length_km": 64.0}
        ],
    }


class NetworkEnvironment:
    def __init__(self, state):
        self.state = deepcopy(state)

    async def query(self, name, arguments):
        device_id, port = arguments["device_id"], arguments["port"]
        device = self.state["devices"].get(device_id)
        if not device or device["port"] != port:
            return {"status": "NO_DATA", "error": "Device or port not found"}
        if not device["managed"]:
            return {"status": "UNAVAILABLE", "error": "Device unmanaged"}
        if name == "query_alarms":
            data = {"alarms": device["alarms"]}
        elif name == "query_device_status":
            data = {"model": device["model"], "managed": True, "port": port}
        elif name == "query_optical_power":
            data = device["power"]
        elif name == "query_config":
            data = device["config"]
        elif name == "query_topology":
            data = {"links": [x for x in self.state["links"] if device_id in {x["a"], x["b"]}]}
        else:
            raise ValueError("Unknown read-only tool")
        return {
            "status": "OK",
            "entity_id": device_id,
            "port": port,
            "data": deepcopy(data),
            "source": "simulator:sim-v1",
        }
