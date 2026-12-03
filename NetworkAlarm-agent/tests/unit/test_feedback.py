from datetime import UTC, datetime, timedelta

import pytest

from netops.domain.diagnosis import findings, numeric_comparisons, parse_field_feedback
from netops.domain.observations import feedback_has_requested_observation

TARGET = {"device_id": "RO002", "port": "P1"}
PEER = {"device_id": "RO001", "port": "P1"}
PENDING = {"request_id": "q", "expected_fields": ["local_rx_dbm", "peer_tx_dbm"]}


def parse(text):
    return parse_field_feedback(text, TARGET, peer=PEER, pending=PENDING)


def test_natural_language_has_object_location_units_time_and_source_spans():
    text = "今天14:30我在本侧光纤配线架用功率计测了收光，读数是负的"  # no invented numeric value
    assert parse(text)["unknown_fields"] == ["local_rx_dbm", "peer_tx_dbm"]
    text = "今天14:30本侧光纤配线架收光读数为 −48 dBm，对站ODF发光实测是+1毫瓦分贝，连接器检查正常。"
    result = parse(text)
    assert result["local_rx_dbm"] == -48 and result["peer_tx_dbm"] == 1
    assert result["time_status"] == "UNKNOWN" and result["time_text"] == "今天14:30"
    assert result["request_id"] == "q"
    for item in result["observations"]:
        a, b = item["source_span"]
        assert text[a:b] == item["source_quote"]
    assert [o["entity_id"] for o in result["observations"]] == ["RO002", "RO001"]


def test_pending_context_can_disambiguate_relative_receive_but_not_location():
    assert parse("ODF收光实测 -48 dBm")["local_rx_dbm"] == -48
    assert "local_rx_dbm" not in parse("收光实测 -48 dBm")
    assert "local_rx_dbm" not in parse("RO009/P1 ODF接收 -48 dBm")
    assert "local_rx_dbm" not in parse("RO009的ODF接收 -48 dBm")
    assert "local_rx_dbm" not in parse("RO002/P2 ODF接收 -48 dBm")


@pytest.mark.parametrize(
    "text",
    [
        "本端ODF接收大概 -48 dBm",
        "本端ODF接收 -48 dBm左右",
        "本端ODF接收 -48，单位不清楚",
        "本端ODF接收未测 -48 dBm",
        "本端ODF接收昨天 -48 dBm",
        "本端ODF接收例如 -48 dBm",
        "本端ODF接收和发送分别 -48 dBm、1 dBm",
        "本端网管显示接收 -48 dBm",
        "本端ODF接收 -480 dBm",
        "对端ODF发送 1 dBm，本端接收 -48 dBm",
        "昨天测的，本端ODF接收 -48 dBm",
        "本端ODF接收 -48 dBm，以上是示例，未实测",
        "本端ODF接收 -48到-47 dBm",
    ],
)
def test_uncertain_incomplete_or_device_port_values_do_not_become_odf_measurements(text):
    assert "local_rx_dbm" not in parse(text)


def test_conflicting_values_retained_but_not_projected_into_numeric_gate():
    result = parse("本端ODF接收 -48 dBm，本端ODF接收 -18 dBm，对端ODF发送 1 dBm")
    assert "local_rx_dbm" not in result and result["conflicts"] == ["local_rx_dbm"]
    assert len(result["observations"]) == 3


def test_conflicting_fresh_feedback_across_messages_does_not_confirm_a_cause():
    now = datetime.now(UTC)
    evidence = [
        {
            "id": str(n),
            "source_type": "human",
            "entity_id": "RO002",
            "observation_type": "field_observation",
            "valid_until": now + timedelta(minutes=5),
            "verification_status": "OBSERVED",
            "value": parse(f"本端ODF接收 {rx} dBm，对端ODF发送 1 dBm"),
        }
        for n, rx in enumerate((-48, -18))
    ]
    assert not findings(evidence, TARGET)


def test_numeric_comparison_is_grounded_arithmetic_not_a_cause_answer():
    e = {
        "id": "threshold",
        "entity_id": "RO002",
        "observation_type": "query_config",
        "value": {"loss_threshold_dbm": -15, "approved_threshold_dbm": -30},
        "valid_until": datetime.now(UTC) + timedelta(minutes=5),
        "verification_status": "OBSERVED",
    }
    comparison = numeric_comparisons([e])[0]
    assert comparison["relation"] == "GREATER_THAN" and comparison["left_minus_right_db"] == 15
    assert comparison["source_evidence_id"] == "threshold" and "cause" not in comparison
    e["valid_until"] = datetime.now(UTC) - timedelta(seconds=1)
    assert not numeric_comparisons([e])


def test_unmeasured_feedback_cannot_complete_pending_observation():
    expected = ["local_rx_dbm", "peer_tx_dbm"]
    assert not feedback_has_requested_observation(parse("还未到现场测量ODF"), expected)
    assert not feedback_has_requested_observation(parse("本侧ODF收光 -48 dBm"), expected)
    assert feedback_has_requested_observation(parse("本侧ODF收光 -48 dBm，对站ODF发光 1 dBm"), expected)
