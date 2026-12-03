"""Offline immutable index publication. Never invoked by Agent/Context Composer."""

import argparse
import asyncio
import json
import time
from datetime import UTC, datetime

from sqlalchemy import func, select, text

from netops.config import Settings
from netops.knowledge.ingestion import POLICY, digest, make_units, scan, validate_units
from netops.knowledge.models import LazyModels, snapshot_identity
from netops.knowledge.service import KnowledgeService
from netops.storage.database import database
from netops.storage.models import KnowledgeIndexVersion, KnowledgeUnit


async def build(cfg):
    knowledge = KnowledgeService(cfg.kb_root)
    engine, sessions = database(cfg.dsn)
    models = LazyModels(cfg)
    version = "idx-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    started = time.monotonic()
    try:
        docs, manifest, counts = scan(knowledge)
        manifest_hash = digest(json.dumps(manifest, ensure_ascii=False, sort_keys=True))
        config = {
            "policy": POLICY,
            "embedding": snapshot_identity(cfg.embedding_model_path),
            "embedding_max_length": cfg.embedding_max_length,
            "view_max_tokens": 800,
            "dimensions": 1024,
            "normalization": "l2",
            "distance": "cosine",
            "whitelist": sorted(set(d["kind"] for d in docs)),
        }
        # Version IDs never reuse an existing generation. Publication occurs after validation.
        async with sessions.begin() as s:
            s.add(
                KnowledgeIndexVersion(
                    index_version=version,
                    source_knowledge_version=knowledge.version,
                    source_manifest_hash=manifest_hash,
                    config=config,
                    status="BUILDING",
                    counts=counts,
                )
            )
        units = []
        for doc in docs:
            units.extend(make_units(doc, models.length))
        validate_units(units)
        for offset in range(0, len(units), 64):
            batch = units[offset : offset + 64]
            scored = [u for u in batch if u["ranking_text"] is not None]
            vectors = await models.encode([u["ranking_text"] for u in scored]) if scored else []
            embeddings = {u["unit_id"]: json.dumps(v) for u, v in zip(scored, vectors)}
            async with sessions.begin() as s:
                for unit in batch:
                    s.add(
                        KnowledgeUnit(
                            index_version=version, **unit, embedding=embeddings.get(unit["unit_id"])
                        )
                    )
            if offset % 512 == 0:
                print(
                    json.dumps(
                        {"generation": version, "stored": min(offset + 64, len(units)), "total": len(units)}
                    ),
                    flush=True,
                )
        # Re-read source hashes before READY. A concurrent corpus change fails the build.
        latest = KnowledgeService(cfg.kb_root)
        _, current_manifest, _ = scan(latest)
        if latest.version != knowledge.version or manifest_hash != digest(
            json.dumps(current_manifest, ensure_ascii=False, sort_keys=True)
        ):
            raise ValueError("Source changed during index build")
        async with sessions.begin() as s:
            total = await s.scalar(
                select(func.count()).select_from(KnowledgeUnit).where(KnowledgeUnit.index_version == version)
            )
            missing = await s.scalar(
                select(func.count())
                .select_from(KnowledgeUnit)
                .where(
                    KnowledgeUnit.index_version == version,
                    KnowledgeUnit.record_kind.in_(["child", "both"]),
                    KnowledgeUnit.embedding.is_(None),
                )
            )
            orphan = await s.scalar(
                text("""SELECT count(*) FROM knowledge_units c LEFT JOIN knowledge_units p
                ON c.index_version=p.index_version AND c.parent_id=p.unit_id
                WHERE c.index_version=:version AND (p.unit_id IS NULL OR p.record_kind NOT IN ('parent','both')
                OR c.library<>p.library OR c.content_hash<>p.content_hash OR c.source_path<>p.source_path)"""),
                {"version": version},
            )
            invalid_vector = await s.scalar(
                text("""SELECT count(*) FROM knowledge_units WHERE index_version=:version
                AND embedding IS NOT NULL AND (vector_dims(embedding)<>1024 OR vector_norm(embedding)=0)"""),
                {"version": version},
            )
            if total != len(units) or missing or orphan or invalid_vector:
                raise ValueError("Persisted index validation failed")
            row = await s.get(KnowledgeIndexVersion, version)
            row.counts = {
                **counts,
                "documents": len(docs),
                "units": len(units),
                **{k: sum(u["record_kind"] == k for u in units) for k in ("parent", "child", "both")},
            }
            row.status = "READY"
        report = {
            "index_version": version,
            "status": "READY",
            "source_manifest_hash": manifest_hash,
            "knowledge_version": knowledge.version,
            "config": config,
            "counts": row.counts,
            "elapsed_seconds": round(time.monotonic() - started, 2),
            "inference": models.metrics,
            "source_manifest": manifest,
        }
        return report
    except Exception:
        async with sessions.begin() as s:
            row = await s.get(KnowledgeIndexVersion, version)
            if row is not None and row.status != "READY":
                row.status = "FAILED"
        raise
    finally:
        models.close()
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(
        description="Build a new READY knowledge generation; does not activate it"
    )
    parser.add_argument("--report", required=True)
    args = parser.parse_args()
    report = asyncio.run(build(Settings()))
    from pathlib import Path

    path = Path(args.report)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(
        json.dumps(
            {k: v for k, v in report.items() if k not in {"source_manifest", "inference"}}, ensure_ascii=False
        )
    )


if __name__ == "__main__":
    main()
