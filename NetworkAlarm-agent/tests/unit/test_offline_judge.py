import pytest

from netops.evaluation_judge import no_answer, validate_grade

RUBRIC = {"required_findings": ["对端发送侧异常"]}


def test_no_answer_is_explicit_and_no_judge_needed():
    grade = no_answer(RUBRIC)
    assert validate_grade(grade, "", [], RUBRIC).root_cause == "no_answer"


@pytest.mark.parametrize("bad", ["quote", "evidence", "missing", "root_quote"])
def test_judge_objective_grounding_rejects_invalid_output(bad):
    grade = no_answer(RUBRIC)
    if bad == "quote":
        grade.required_findings[0].quote = "不在报告中的引句"
    if bad == "evidence":
        grade.required_findings[0].evidence_ids = ["invented"]
    if bad == "missing":
        grade.required_findings = []
    if bad == "root_quote":
        grade.root_cause = "correct"
    with pytest.raises(ValueError):
        validate_grade(grade, "尚不能确定对端异常。", ["E01"], RUBRIC)


def test_negation_quoting_does_not_automatically_award_lexical_credit():
    # Semantic verdict is a judge/human responsibility; grounding is not semantic proof.
    grade = no_answer(RUBRIC)
    grade.required_findings[0].quote = "尚不能确定对端异常。"
    assert validate_grade(grade, "尚不能确定对端异常。", [], RUBRIC).required_findings[0].result == "missed"


def test_operational_modules_do_not_import_offline_judge_or_answers():
    import ast

    from netops.config import ROOT

    for directory in ["agent", "runtime", "tools", "storage", "knowledge"]:
        for path in (ROOT / "src/netops" / directory).glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.ImportFrom):
                    assert not (node.module or "").startswith("netops.evaluation"), path


def test_offline_numeric_facts_respect_port_and_saved_freshness():
    from netops.evaluation_judge import objective_checks

    base = {"entity_id": "RO002", "source_type": "tool", "freshness": "FRESH"}
    power = {
        **base,
        "id": "p",
        "observation_type": "query_optical_power",
        "value": {"rx_dbm": -18, "_query": {"port": "P1"}},
    }
    cfg = {
        **base,
        "id": "c",
        "observation_type": "query_config",
        "value": {"loss_threshold_dbm": -15, "approved_threshold_dbm": -30, "_query": {"port": "P1"}},
    }
    record = {"final_view": {"evidence": [power, cfg]}, "events": []}
    facts = objective_checks(record)["numeric_facts"]
    assert [f["relation"] for f in facts] == ["LESS_THAN", "GREATER_THAN"]
    cfg["value"]["_query"]["port"] = "P2"
    assert not objective_checks(record)["numeric_facts"]
    cfg["value"]["_query"]["port"] = "P1"
    power["freshness"] = "STALE"
    assert not objective_checks(record)["numeric_facts"]
