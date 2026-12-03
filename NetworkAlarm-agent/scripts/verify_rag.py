"""Read-only integrity acceptance for the configured READY generation. No GPU/LLM."""

import argparse
import asyncio
import json
from pathlib import Path

from sqlalchemy import select, text

from netops.config import Settings
from netops.knowledge.ingestion import digest, scan
from netops.knowledge.service import KnowledgeRequest, KnowledgeService
from netops.storage.database import database
from netops.storage.models import KnowledgeIndexVersion, KnowledgeUnit


async def main(args):
    cfg = Settings()
    engine, sessions = database(cfg.dsn)
    kb = KnowledgeService(cfg.kb_root, cfg, sessions)
    if kb.retrieval is None:
        raise SystemExit("Requires a configured READY index")
    try:
        version = await kb.retrieval.version()
        docs, manifest, counts = scan(kb)
        assert version.source_manifest_hash == digest(
            json.dumps(manifest, ensure_ascii=False, sort_keys=True)
        )
        expected = {d["source_path"]: d for d in docs}
        async with sessions() as s:
            parents = list(
                (
                    await s.scalars(
                        select(KnowledgeUnit).where(
                            KnowledgeUnit.index_version == cfg.rag_index_version,
                            KnowledgeUnit.record_kind.in_(["parent", "both"]),
                        )
                    )
                ).all()
            )
            assert len(parents) == len(docs)
            for p in parents:
                assert p.source_path in expected and p.body_text == expected[p.source_path]["text"]
                assert p.content_hash == expected[p.source_path]["content_hash"]
            orphans = await s.scalar(
                text("""SELECT count(*) FROM knowledge_units c LEFT JOIN knowledge_units p
                ON c.index_version=p.index_version AND c.parent_id=p.unit_id WHERE c.index_version=:v
                AND (p.unit_id IS NULL OR p.record_kind NOT IN ('parent','both') OR c.library<>p.library
                OR c.content_hash<>p.content_hash OR c.source_path<>p.source_path)"""),
                {"v": cfg.rag_index_version},
            )
            bad_vector = await s.scalar(
                text("""SELECT count(*) FROM knowledge_units WHERE index_version=:v
                AND record_kind IN ('child','both') AND (embedding IS NULL OR vector_dims(embedding)<>1024 OR vector_norm(embedding)=0)"""),
                {"v": cfg.rag_index_version},
            )
            sop_in_index = await s.scalar(
                text("""SELECT count(*) FROM knowledge_units WHERE index_version=:v
                AND (source_path LIKE '%/06-告警处理流程SOP/%' OR source_path LIKE '%/SOP-%.md' OR source_path LIKE '%.json')"""),
                {"v": cfg.rag_index_version},
            )
            generations = [
                {"version": r.index_version, "status": r.status}
                for r in (
                    await s.scalars(select(KnowledgeIndexVersion).order_by(KnowledgeIndexVersion.created_at))
                ).all()
            ]
            size = await s.scalar(text("SELECT pg_total_relation_size('knowledge_units')"))
        assert orphans == bad_vector == sop_in_index == 0
        code = await kb.asearch(KnowledgeRequest(query="RLOS", knowledge_kind="text", device_model="FONST"))
        assert code["route"] == "exact" and code["refs"] and not kb.retrieval.models.metrics
        report = {
            "status": "PASSED_READ_ONLY_ENGINEERING",
            "index_version": cfg.rag_index_version,
            "parent_body_exact_checks": len(parents),
            "orphans": orphans,
            "invalid_vectors": bad_vector,
            "sop_units_in_hybrid_index": sop_in_index,
            "exact_access_gpu_calls": len(kb.retrieval.models.metrics),
            "knowledge_units_total_relation_bytes_all_generations": size,
            "generations": generations,
            "counts": counts,
        }
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print(json.dumps(report, ensure_ascii=False))
    finally:
        kb.retrieval.models.close()
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default="artifacts/rag/integrity-verification.json")
    asyncio.run(main(parser.parse_args()))
