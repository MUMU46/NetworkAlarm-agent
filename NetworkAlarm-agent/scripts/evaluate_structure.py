"""Controlled lexical structure comparison at the same distinct Parent budget."""

import argparse
import asyncio
import json
import time
from pathlib import Path
from types import SimpleNamespace

from evaluate_retrieval import metrics
from sqlalchemy import select

from netops.config import Settings
from netops.knowledge.retrieval import LexicalIndex
from netops.knowledge.service import KnowledgeService
from netops.storage.database import database
from netops.storage.models import KnowledgeUnit


async def main(args):
    cfg = Settings()
    engine, sessions = database(cfg.dsn)
    kb = KnowledgeService(cfg.kb_root, cfg, sessions)
    data = json.loads(Path(args.dataset).read_text())
    traces = {"child_views": [], "whole_parent": []}
    try:
        await kb.retrieval.version()
        indexes = {}
        async with sessions() as s:
            for lib in {q["library"] for q in data["queries"]}:
                rows = list(
                    (
                        await s.scalars(
                            select(KnowledgeUnit)
                            .where(
                                KnowledgeUnit.index_version == cfg.rag_index_version,
                                KnowledgeUnit.library == lib,
                            )
                            .order_by(KnowledgeUnit.unit_id)
                        )
                    ).all()
                )
                indexes[lib] = {
                    "child_views": LexicalIndex([r for r in rows if r.record_kind in {"child", "both"}]),
                    "whole_parent": LexicalIndex(
                        [
                            SimpleNamespace(
                                unit_id=r.unit_id,
                                parent_id=r.parent_id,
                                source_path=r.source_path,
                                ranking_text=f"庫 {r.library} 種類 {r.kind} 代碼 {' '.join(r.codes)} 章節 {r.section}\n{r.body_text}",
                            )
                            for r in rows
                            if r.record_kind in {"parent", "both"}
                        ]
                    ),
                }
        for q in data["queries"]:
            for kind in traces:
                idx = indexes[q["library"]][kind]
                lookup = {r.unit_id: r for r in idx.rows}
                start = time.monotonic()
                ranked = idx.search(q["query"], len(idx.rows))
                seen = set()
                sources = []
                for uid, _ in ranked:
                    row = lookup[uid]
                    if row.parent_id not in seen:
                        seen.add(row.parent_id)
                        sources.append(row.source_path)
                    if len(sources) == 20:
                        break
                traces[kind].append(
                    {
                        "id": q["id"],
                        "gold": q["gold_sources"],
                        "sources": sources,
                        "wrong_library": 0,
                        "integrity": True,
                        "latency_ms": (time.monotonic() - start) * 1000,
                    }
                )
        report = {
            "status": data["status"],
            "index_version": cfg.rag_index_version,
            "comparison": "同库、相同元数据、相同分词；完整 BM25 候选排序后去重取20个Parent，无Rerank子候选预算；仅排序延迟",
            "metrics": {kind: metrics(items) for kind, items in traces.items()},
            "traces": traces,
        }
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print(json.dumps(report["metrics"], ensure_ascii=False))
    finally:
        kb.retrieval.models.close()
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="evals/retrieval-candidates.json")
    parser.add_argument("--report", default="artifacts/rag/structure-evaluation.json")
    asyncio.run(main(parser.parse_args()))
