"""Controlled BM25 comparison: same scope, metadata and 20 distinct Parent budget."""

import argparse
import asyncio
import json
import time
from collections import defaultdict
from types import SimpleNamespace

from evaluate_retrieval import load_samples, metrics, save_report, scope, trace
from sqlalchemy import select

from netops.config import Settings
from netops.knowledge.ingestion import clean
from netops.knowledge.retrieval import LexicalIndex
from netops.knowledge.service import KnowledgeService
from netops.storage.database import database
from netops.storage.models import KnowledgeUnit


async def main(args):
    cfg = Settings()
    engine, sessions = database(cfg.dsn)
    kb = KnowledgeService(cfg.kb_root, cfg, sessions)
    raw, samples = load_samples(args.dataset, args.split)
    samples = [s for s in samples if s["route"] in {"known", "predicted"}]
    output = defaultdict(list)
    try:
        await kb.retrieval.version()
        indexes = {}
        parents = {}
        async with sessions() as session:
            for library in {scope(s, kb) for s in samples} - {None}:
                rows = list(
                    (
                        await session.scalars(
                            select(KnowledgeUnit)
                            .where(
                                KnowledgeUnit.index_version == cfg.rag_index_version,
                                KnowledgeUnit.library == library,
                            )
                            .order_by(KnowledgeUnit.unit_id)
                        )
                    ).all()
                )
                parents.update({r.unit_id: r for r in rows if r.record_kind in {"parent", "both"}})
                indexes[library] = {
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
        for sample in samples:
            for mode, index in indexes[scope(sample, kb)].items():
                start = time.monotonic()
                lookup = {r.unit_id: r for r in index.rows}
                ranked = index.search(sample["query"], len(index.rows))
                seen = set()
                selected = []
                for uid, _ in ranked:
                    row = lookup[uid]
                    if row.parent_id in seen:
                        continue
                    seen.add(row.parent_id)
                    selected.append(parents[row.parent_id])
                    if len(selected) == 20:
                        break
                elapsed = (time.monotonic() - start) * 1000
                result = [
                    {
                        "ref": {"source_path": r.source_path, "library": r.library},
                        "text": r.body_text,
                        "integrity": r.body_text
                        == clean((kb.root / r.source_path).read_text(encoding="utf-8-sig")),
                    }
                    for r in selected
                ]
                output[mode].append(trace(sample, result, "OK" if result else "NO_MATCH", elapsed, kb))
        report = {
            "dataset": args.dataset,
            "dataset_status": raw["status"],
            "split": args.split,
            "index_version": cfg.rag_index_version,
            "comparison": "Same scope/metadata/tokenizer; rank all candidates and deduplicate to 20 distinct Parents. Ranking latency only; not the bounded Hybrid pipeline.",
            "metrics": {mode: metrics(rows) for mode, rows in output.items()},
            "traces": output,
        }
        print(json.dumps(report["metrics"], ensure_ascii=False))
        save_report(args.report, report)
    finally:
        if kb.retrieval:
            kb.retrieval.models.close()
        await engine.dispose()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", default="evals/retrieval-candidates-v2.json")
    p.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    p.add_argument("--report")
    asyncio.run(main(p.parse_args()))
