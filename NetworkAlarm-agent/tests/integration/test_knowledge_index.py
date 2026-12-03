import uuid
from copy import deepcopy

import pytest
from sqlalchemy import text

from netops.knowledge.ingestion import digest
from netops.knowledge.retrieval import Retrieval
from netops.knowledge.service import KnowledgeService
from netops.storage.database import database
from netops.storage.models import KnowledgeIndexVersion, KnowledgeUnit

pytestmark = pytest.mark.integration


async def test_pgvector_parent_return_dedup_versions_and_source_validation(cfg, tmp_path):
    cfg = cfg.model_copy(update={"rag_mode": "bm25", "rag_index_version": "test-" + str(uuid.uuid4())})
    engine, sessions = database(cfg.dsn)
    kb = KnowledgeService(cfg.kb_root)
    path = tmp_path / "source.md"
    path.write_text("完整父流程：若小于 -30 dBm，先清洁；否则检查配置。不得盲目更换。步骤三返回步骤一。")
    # Test Parent source under configured knowledge root, without modifying corpus.
    kb.root = tmp_path
    h = digest(path.read_bytes())
    version = cfg.rag_index_version
    try:
        async with sessions.begin() as s:
            s.add(
                KnowledgeIndexVersion(
                    index_version=version,
                    source_knowledge_version=kb.version,
                    source_manifest_hash="test",
                    config={},
                    status="BUILDING",
                    counts={},
                )
            )
        async with sessions.begin() as s:
            common = dict(
                index_version=version,
                parent_id="p",
                library="OTN",
                kind="alarm",
                codes=["RLOS"],
                source_path="source.md",
                section="document",
                content_hash=h,
                sop_refs=[],
                coverage="whole_document",
            )
            s.add(
                KnowledgeUnit(
                    **common,
                    unit_id="p",
                    record_kind="parent",
                    body_text=path.read_text(),
                    ranking_text=None,
                    embedding=None,
                )
            )
            for i in range(3):
                s.add(
                    KnowledgeUnit(
                        **common,
                        unit_id="c" + str(i),
                        record_kind="child",
                        body_text=None,
                        ranking_text="光功率 异常 检查 配置 " + str(i),
                        embedding="[" + ",".join(["1"] + ["0"] * 1023) + "]",
                    )
                )
        retrieval = Retrieval(cfg, sessions, kb)
        with pytest.raises(Exception, match="READY"):
            await retrieval.search("光功率", "OTN")
        async with sessions.begin() as s:
            (await s.get(KnowledgeIndexVersion, version)).status = "READY"
        result = await retrieval.search("光功率 配置", "OTN")
        assert len(result["parents"]) == 1 and len(result["parents"][0]["hits"]) == 2
        assert result["parents"][0]["text"] == path.read_text()
        assert not retrieval.models.metrics
        ref = result["text_refs"][0]
        bad = deepcopy(ref)
        bad["library"] = "FW"
        with pytest.raises(ValueError, match="mismatch"):
            await retrieval.parent(bad)
        bad = deepcopy(ref)
        bad["index_version"] = "other"
        with pytest.raises(ValueError, match="generation"):
            await retrieval.parent(bad)
        bad = deepcopy(ref)
        bad["child_ids"] = ["does-not-exist"]
        with pytest.raises(ValueError, match="Child"):
            await retrieval.parent(bad)
        # Actual exact pgvector cosine query, not a mocked vector database.
        async with sessions() as s:
            score = await s.scalar(
                text(
                    "SELECT embedding <=> embedding FROM knowledge_units WHERE index_version=:v AND unit_id='c0'"
                ),
                {"v": version},
            )
            assert score == 0
        path.write_text("changed")
        with pytest.raises(ValueError, match="changed"):
            await retrieval.parent(ref)
    finally:
        async with sessions.begin() as s:
            await s.execute(KnowledgeUnit.__table__.delete().where(KnowledgeUnit.index_version == version))
            await s.execute(
                KnowledgeIndexVersion.__table__.delete().where(KnowledgeIndexVersion.index_version == version)
            )
        await engine.dispose()
