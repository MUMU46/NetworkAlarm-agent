import uuid
from datetime import UTC, datetime

import pytest

from netops.api.app import NewIncident
from netops.bootstrap import application
from netops.domain.evidence import allowed_targets, freshness
from netops.storage.models import SimulatorInstance
from netops.tools.gateway import ToolGateway

pytestmark = pytest.mark.integration


async def test_independent_multiport_snapshots_survive_reopen_without_oracle_fields(cfg):
    async with application(cfg) as app:
        a = await app.runtime.create(
            NewIncident(
                content="RO002 P2异常", scenario="fiber-v3", port="P2", client_request_id=str(uuid.uuid4())
            )
        )
        b = await app.runtime.create(
            NewIncident(content="RO002 门限异常", scenario="config", client_request_id=str(uuid.uuid4()))
        )
        first = await app.repository.simulator_state(a["run_id"])
        async with app.sessions.begin() as s:
            row = await s.get(SimulatorInstance, b["incident_id"])
            row.state = {**row.state, "version": "changed-only-second"}
    async with application(cfg) as app:
        restored = await app.repository.simulator_state(a["run_id"])
        assert restored == first and "ports" in restored["devices"]["RO002"]
        assert "hidden_root_causes" not in str(restored)
        assert (await app.repository.simulator_state(b["run_id"]))["version"] == "changed-only-second"


async def test_gateway_sample_time_scope_and_performance_share_existing_persistence(cfg):
    async with application(cfg) as app:
        ids = await app.runtime.create(
            NewIncident(content="RO002光口异常", scenario="fiber-v2", client_request_id=str(uuid.uuid4()))
        )
        state = {**ids, "target": {"device_id": "RO002", "port": "P1"}, "evidence_ids": []}
        gateway = ToolGateway(app.repository, 8)

        async def query(name, device="RO002", port="P1"):
            state["action"] = {
                "action_id": str(uuid.uuid4()),
                "tool_name": name,
                "arguments": {"device_id": device, "port": port},
            }
            result = await gateway.execute(state)
            ev = await app.repository.observe({**state, "result_ref": result})
            state["evidence_ids"] += [e["id"] for e in ev]
            return ev

        stale = (await query("query_optical_power"))[0]
        assert freshness(stale) == "STALE"
        assert (datetime.now(UTC) - stale["observed_at"]).total_seconds() >= 300
        topology = (await query("query_topology"))[0]
        assert ("RO003", "P1") in allowed_targets(state["target"], [topology])
        assert ("RO002", "P2") in allowed_targets(state["target"], [topology])
        await query("query_optical_power", "RO003", "P1")
        with pytest.raises(ValueError, match="authorization"):
            await query("query_alarms", "RO004", "P2")
        ids2 = await app.runtime.create(
            NewIncident(content="性能误码异常", scenario="performance", client_request_id=str(uuid.uuid4()))
        )
        state.update(**ids2, evidence_ids=[])
        ev = (await query("query_performance"))[0]
        assert ev["value"]["metrics"][0]["code"] == "CHAN_BER"
