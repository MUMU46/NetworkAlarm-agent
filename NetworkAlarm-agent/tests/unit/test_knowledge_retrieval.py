from copy import deepcopy
from types import SimpleNamespace

import pytest

from netops.config import Settings
from netops.knowledge.ingestion import make_units, scan, validate_units
from netops.knowledge.retrieval import fuse
from netops.knowledge.service import KnowledgeRequest, KnowledgeService


@pytest.fixture(scope="module")
def kb():
    return KnowledgeService(Settings().kb_root)


def doc(text, library="OTN"):
    return dict(
        library=library,
        kind="alarm",
        codes=["RLOS"],
        source_path="02-告警处理/RLOS.md",
        content_hash="sha256",
        text=text,
        sop_refs=[],
    )


def test_short_document_is_one_both_row():
    units = make_units(doc("# 丢光\n不能直接更换器件。阈值 -30 dBm。"), len, 800)
    assert len(units) == 1 and units[0]["record_kind"] == "both"
    assert units[0]["unit_id"] == units[0]["parent_id"]
    assert "不能" in units[0]["body_text"] and "-30 dBm" in units[0]["body_text"]
    validate_units(units)


def test_long_parent_preserves_conditions_tables_cross_steps_and_library_identity():
    text = (
        "# 流程\n"
        + (
            "## 第一步\n若小于 -30 dBm，跳到步骤三；否则不可更换。\n\n|值|动作|\n|---|---|\n|-30 dBm|检查|\n\n"
            * 5
        )
        + "## 步骤三\n引用 SOP-X，返回第一步。"
    )
    original = doc(text)
    units = make_units(original, len, 120)
    assert units[0]["body_text"] == text and units[0]["ranking_text"] is None
    assert all(u["body_text"] is None for u in units[1:])
    assert len({u["ranking_text"] for u in units[1:]}) == len(units) - 1
    other = make_units(doc(text, "FW"), len, 120)
    assert units[0]["parent_id"] != other[0]["parent_id"]
    validate_units(units)
    assert original == doc(text)
    broken = deepcopy(units)
    broken[-1]["library"] = "FW"
    with pytest.raises(ValueError, match="Parent"):
        validate_units(broken)


def test_explicit_whitelist_excludes_all_sop_and_unrelated_md(kb):
    docs, manifest, counts = scan(kb)
    assert counts["excluded_sop_json"] > 1000 and counts["excluded_sop_md"] > 1000
    assert len(docs) > 1000
    assert all(
        "/06-告警处理流程SOP/" not in d["source_path"] and "SOP-" not in d["source_path"] for d in docs
    )
    assert all(d["kind"] in {"alarm", "performance", "signal_flow", "appendix"} for d in docs)
    assert any(m["policy"] == "structured_json_only" for m in manifest)


def test_rrf_caps_same_parent_before_rerank_and_is_deterministic():
    parents = {"a": "p", "b": "p", "c": "p", "d": "q", "e": "r"}
    result = fuse([[("a", 9), ("b", 8), ("c", 7), ("d", 6)], [("e", 1), ("c", 0.5)]], 2, parents)
    assert sum(parents[u] == "p" for u, _ in result) == 2
    assert {"q", "r"} <= {parents[u] for u, _ in result}
    assert result == fuse([[("a", 9), ("b", 8), ("c", 7), ("d", 6)], [("e", 1), ("c", 0.5)]], 2, parents)


async def test_exact_code_and_step_never_call_semantic_or_gpu(kb):
    class Forbidden:
        async def search(self, *a, **kw):
            raise AssertionError("Unexpected GPU search")

    kb.retrieval = Forbidden()
    result = await kb.asearch(
        KnowledgeRequest(query="RLOS", knowledge_kind="text", device_model="FONST 5000")
    )
    assert result["route"] == "exact" and result["refs"]
    ref = result["refs"][0]
    graph = kb.get_sop(ref)
    step = graph["steps"][0]["id"]
    result = await kb.asearch(KnowledgeRequest(sop_ref=ref, reference=step))
    assert result["route"] == "reference" and result["result"]["step"]["id"] == step
    kb.retrieval = None


async def test_semantic_unscoped_or_unavailable_is_explicit(kb):
    result = await kb.asearch(KnowledgeRequest(query="光功率正常仍然无法成帧", knowledge_kind="text"))
    assert result["status"] == "SCOPE_REQUIRED"
    result = await kb.asearch(
        KnowledgeRequest(query="光功率正常仍然无法成帧", knowledge_kind="text", device_model="FONST")
    )
    assert result["status"] == "UNAVAILABLE"


def test_sop_markdown_direct_section_not_hybrid(kb):
    from netops.knowledge.ingestion import sections

    ref = kb.lookup("RLOS", "OTN")[0]
    lib = kb.registry.lib_by_tag("OTN")
    text = (kb.root / lib["vault"] / lib["md_dir"] / (ref["sop_id"] + ".md")).read_text()
    key, body = sections(text)[0]
    assert kb.get_sop_section(ref, key)["text"] == body
    with pytest.raises(ValueError, match="Unknown Markdown"):
        kb.get_sop_section(ref, "nonexistent")


async def test_semantic_failure_and_opt_in_degradation_are_explicit(kb):
    from netops.knowledge.models import InferenceUnavailable

    class Broken:
        async def search(self, *a):
            raise InferenceUnavailable("GPU unavailable")

    kb.cfg = SimpleNamespace(rag_mode="hybrid_rerank")
    kb.retrieval = Broken()
    try:
        result = await kb.asearch(
            KnowledgeRequest(
                query="收光正常仍然无法成帧的排查依据", knowledge_kind="text", device_model="FONST"
            )
        )
        assert result["status"] == "FAILED" and result["error_type"] == "InferenceUnavailable"
        assert result["refs"] == [] and "GPU unavailable" in result["limitations"]
    finally:
        kb.retrieval = None


def test_model_snapshot_identity_detects_same_size_weight_change(tmp_path):
    from netops.knowledge.models import snapshot_identity

    (tmp_path / "config.json").write_text("{}")
    (tmp_path / "tokenizer.json").write_text("{}")
    weight = tmp_path / "model.safetensors"
    weight.write_bytes(b"12345678")
    a = snapshot_identity(tmp_path)
    weight.write_bytes(b"abcdefgh")
    b = snapshot_identity(tmp_path)
    assert a["identity"] != b["identity"]


def test_child_id_cannot_be_used_as_parent_section_and_repeated_full_read_is_bounded():
    from netops.agent.actions import RetrieveAction
    from netops.agent.planner import validate_text_navigation

    ref = dict(
        kind="text",
        index_version="v",
        parent_id="p",
        library="OTN",
        content_hash="h",
        knowledge_version="k",
        source_path="source.md",
        section="document",
        child_ids=["child-hash"],
    )
    action = RetrieveAction(
        kind="RETRIEVE", query="读取线路流程", text_ref=ref, reference="section:child-hash"
    )
    context = {"knowledge_section_catalog": {"p": ["h0:线路流程", "h1:操作步骤（线路中断）"]}}
    with pytest.raises(ValueError, match="Child IDs"):
        validate_text_navigation(action, context)
    action.reference = None
    with pytest.raises(ValueError, match="already loaded"):
        validate_text_navigation(action, context)
    action.reference = "section:h1:操作步骤（线路中断）"
    validate_text_navigation(action, context)


def test_run_manifest_pins_retrieval_mode_and_generation():
    from netops.config import version_manifest

    cfg = Settings(_env_file=None, rag_mode="bm25", rag_index_version="index-a")
    a = version_manifest(cfg, "knowledge")["agent_version"]
    cfg.rag_index_version = "index-b"
    assert a != version_manifest(cfg, "knowledge")["agent_version"]
    cfg.rag_index_version = "index-a"
    cfg.rag_mode = "exact"
    assert a != version_manifest(cfg, "knowledge")["agent_version"]


def test_parent_id_selection_uses_state_version_and_rejects_unknown_or_changed_identity():
    from netops.agent.actions import Decision
    from netops.agent.planner import accept_decision

    ref = dict(
        kind="text",
        index_version="v",
        parent_id="p",
        library="OTN",
        content_hash="h",
        knowledge_version="k",
        source_path="source.md",
        section="document",
        child_ids=["child"],
    )
    state = {
        "plan": [],
        "target": {"device_id": "D", "port": "P", "model": "FONST"},
        "text_knowledge_refs": [ref],
        "hypotheses": [],
        "run_id": "r",
        "budget": {"decisions": 1},
    }
    d = Decision(
        plan_update=[{"id": "section-read", "objective": "读取已知章节", "action_type": "RETRIEVE"}],
        action={
            "kind": "RETRIEVE",
            "step_id": "section-read",
            "query": "读取流程",
            "knowledge_kind": "text",
            "text_ref": "p",
            "reference": "section:h0:流程",
        },
    )
    action, *_ = accept_decision(state, d, None, [])
    assert action["text_ref"] == ref and state["text_knowledge_refs"] == [ref]
    d.action.text_ref = "invented"
    with pytest.raises(ValueError, match="Unknown parent_id"):
        accept_decision(state, d, None, [])
    from netops.knowledge.schemas import TextRef

    d.action.text_ref = TextRef.model_validate({**ref, "content_hash": "changed"})
    with pytest.raises(ValueError, match="Unknown text reference"):
        accept_decision(state, d, None, [])


def test_model_navigation_schema_enumerates_real_addresses_and_omits_child_metadata():
    from netops.agent.model import decision_json_schema

    context = {
        "plan": [],
        "text_knowledge_refs": [{"parent_id": "p"}],
        "knowledge_section_catalog": {"p": ["h0:流程", "h1:操作步骤（中断）"]},
    }
    schema = decision_json_schema(context)
    action = schema["$defs"]["RetrieveAction"]
    assert action["properties"]["text_ref"]["anyOf"][0]["enum"] == ["p"]
    assert action["allOf"][0]["then"]["properties"]["reference"]["enum"] == [
        "section:h0:流程",
        "section:h1:操作步骤（中断）",
    ]
    assert "TextRef" not in schema["$defs"]
