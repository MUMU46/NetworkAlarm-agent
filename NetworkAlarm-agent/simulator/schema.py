"""Observable contracts; evaluator answers are deliberately absent."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Alarm(Strict):
    code: str
    severity: Literal["critical", "major", "minor", "warning"] = "major"
    age_seconds: int = Field(default=60, ge=0)
    correlation_group: str | None = None


class OpticalPower(Strict):
    rx_dbm: float | None = None
    tx_dbm: float | None = None
    location: Literal["device_port"] = "device_port"
    direction: Literal["receive", "transmit", "UNKNOWN"] = "UNKNOWN"


class OpticalConfig(Strict):
    loss_threshold_dbm: float | None = None
    approved_threshold_dbm: float | None = None
    laser: Literal["ON", "OFF", "UNKNOWN"] = "UNKNOWN"


class Performance(Strict):
    code: str
    value: float
    unit: str
    window_seconds: int = Field(gt=0)
    reference: dict | None = None


class Port(Strict):
    alarms: list[Alarm] = Field(default_factory=list)
    power: OpticalPower | None = None
    config: OpticalConfig = Field(default_factory=OpticalConfig)
    performance: list[Performance] = Field(default_factory=list)
    unavailable: list[str] = Field(default_factory=list)
    sample_age_seconds: int = Field(default=0, ge=0)


class Device(Strict):
    model: str
    managed: bool = True
    reachable: bool = True
    ports: dict[str, Port]


class Link(Strict):
    id: str
    a: str
    b: str
    a_port: str
    b_port: str
    length_km: float = Field(gt=0)


class Network(Strict):
    devices: dict[str, Device]
    links: list[Link]

    @model_validator(mode="after")
    def connected_endpoints(self):
        if len({link.id for link in self.links}) != len(self.links):
            raise ValueError("Duplicate link IDs")
        for link in self.links:
            for dev, port in [(link.a, link.a_port), (link.b, link.b_port)]:
                if dev not in self.devices or port not in self.devices[dev].ports:
                    raise ValueError("Dangling topology endpoint")
        return self


class Change(Strict):
    path: str
    value: object


class Transition(Strict):
    at_seconds: int = Field(ge=0)
    changes: list[Change]


class Scenario(Strict):
    id: str
    label: str
    category: str
    review_status: Literal["SIMULATED_CANDIDATE_UNREVIEWED"]
    knowledge_sources: list[str] = Field(min_length=1)
    topology_id: str
    target: dict[str, str]
    overrides: list[Change]
    transitions: list[Transition] = Field(default_factory=list)


def apply_changes(network, changes):
    """Restricted JSON pointers to existing observable fields only."""
    for change in changes:
        path, value = change["path"], change["value"]
        parts = path.strip("/").split("/")
        if not path.startswith("/") or parts[0] not in {"devices", "links"}:
            raise ValueError("Change must address observable network data")
        parent = network
        for part in parts[:-1]:
            parent = parent[int(part)] if isinstance(parent, list) else parent[part]
        key = int(parts[-1]) if isinstance(parent, list) else parts[-1]
        if isinstance(parent, dict) and key not in parent:
            raise ValueError("Change cannot introduce an unregistered field")
        parent[key] = value
    Network.model_validate({k: network[k] for k in ("devices", "links")})
    return network
