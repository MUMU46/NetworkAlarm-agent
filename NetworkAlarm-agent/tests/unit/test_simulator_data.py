import json
from copy import deepcopy

import pytest
from pydantic import ValidationError

from netops.config import ROOT
from simulator.environment import NetworkEnvironment, catalog, seed
from simulator.schema import Scenario


def test_catalog_schema_rejects_hidden_answers_and_unknown_override_fields():
    entry = deepcopy(next(iter(catalog().values())))
    entry["hidden_root_cause"] = "forbidden"
    with pytest.raises(ValidationError):
        Scenario.model_validate(entry)


@pytest.mark.parametrize("name", ["fiber", "module", "config"])
async def test_legacy_snapshots_keep_tool_contract(name):
    state = seed(name)
    env = NetworkEnvironment(state)
    result = await env.query("query_optical_power", {"device_id": "RO002", "port": "P1"})
    assert result["data"]["rx_dbm"] == state["devices"]["RO002"]["power"]["rx_dbm"]
    assert result["source"] == "simulator:sim-v1"
    assert not {"scenario", "hidden_root_causes", "gold", "knowledge_sources"} & result.keys()


def test_candidate_roots_are_separate_from_runtime_snapshot():
    data = json.loads((ROOT / "evals/diagnosis-candidates.json").read_text())
    assert data["tasks"]
    for task in data["tasks"]:
        snapshot = seed(task["scenario_id"])
        dumped = json.dumps(snapshot)
        assert "hidden_root" not in dumped and "acceptable_terms" not in dumped
        assert "operator_profile" not in dumped and "knowledge_sources" not in dumped
