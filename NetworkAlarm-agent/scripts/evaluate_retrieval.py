"""Reproducible ablations against a reviewable, explicitly unvalidated candidate set."""

import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import select

from netops.config import Settings
from netops.knowledge.ingestion import clean
from netops.knowledge.retrieval import LexicalIndex
from netops.knowledge.service import KnowledgeService
from netops.storage.database import database
from netops.storage.models import KnowledgeUnit


def metrics(results):
    reciprocal = []
    for result in results:
        ranks = [i for i, p in enumerate(result["sources"], 1) if p in result["gold"]]
        reciprocal.append(1 / min(ranks) if ranks else 0)
    latencies = sorted(r["latency_ms"] for r in results)
    return {
        "queries": len(results),
        "parent_recall_at_5": sum(any(p in r["gold"] for p in r["sources"][:5]) for r in results)
        / len(results),
        "parent_recall_at_20": sum(any(p in r["gold"] for p in r["sources"][:20]) for r in results)
        / len(results),
        "mrr_at_20": statistics.mean(reciprocal),
        "wrong_library_rate": sum(r["wrong_library"] for r in results)
        / max(1, sum(len(r["sources"]) for r in results)),
        "latency_p50_ms": statistics.median(latencies),
        "latency_p95_ms": latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))],
        "returned_parent_exact_integrity": all(r["integrity"] for r in results),
    }


async def main(args):
    cfg = Settings()
    engine, sessions = database(cfg.dsn)
    kb = KnowledgeService(cfg.kb_root, cfg, sessions)
    if kb.retrieval is None:
        raise SystemExit("Configure a READY index and non-exact RAG_MODE")
    data = json.loads(Path(args.dataset).read_text())
    r = kb.retrieval
    report = {
        "dataset_status": data["status"],
        "index_version": cfg.rag_index_version,
        "ablations": {},
        "traces": {},
    }
    try:
        await r.validate()
        for mode in ("bm25", "dense", "hybrid", "hybrid_rerank"):
            traces = []
            for q in data["queries"]:
                result = await r.search(q["query"], q["library"], mode=mode, top_k=20)
                parents = result["parents"]
                integrity = all(
                    p["text"] == clean((kb.root / p["ref"]["source_path"]).read_text(encoding="utf-8-sig"))
                    for p in parents
                )
                traces.append(
                    {
                        "id": q["id"],
                        "gold": q["gold_sources"],
                        "sources": [p["ref"]["source_path"] for p in parents],
                        "wrong_library": sum(p["ref"]["library"] != q["library"] for p in parents),
                        "latency_ms": result["latency_ms"],
                        "integrity": integrity,
                        "status": result["status"],
                        "hits": [{"ref": p["ref"], "hits": p["hits"]} for p in parents],
                    }
                )
            report["ablations"][mode] = metrics(traces)
            report["traces"][mode] = traces
            print(json.dumps({"mode": mode, **report["ablations"][mode]}, ensure_ascii=False), flush=True)
        # Whole/complete-topic baseline: BM25 over intact Parent body, same corpus/scope/gold.
        # No oversized dense input is silently truncated to manufacture a comparison.
        rows = {}
        async with sessions() as s:
            for row in (
                await s.scalars(
                    select(KnowledgeUnit).where(
                        KnowledgeUnit.index_version == cfg.rag_index_version,
                        KnowledgeUnit.record_kind.in_(["parent", "both"]),
                    )
                )
            ).all():
                rows.setdefault(row.library, []).append(
                    SimpleNamespace(
                        unit_id=row.unit_id,
                        source_path=row.source_path,
                        ranking_text=f"{row.library} {row.kind} {row.section}\n{row.body_text}",
                    )
                )
        traces = []
        lexical = {library: LexicalIndex(scoped) for library, scoped in rows.items()}
        for q in data["queries"]:
            start = time.monotonic()
            scoped = rows[q["library"]]
            lookup = {row.unit_id: row for row in scoped}
            ranked = lexical[q["library"]].search(q["query"], 20)
            traces.append(
                {
                    "id": q["id"],
                    "gold": q["gold_sources"],
                    "sources": [lookup[uid].source_path for uid, _ in ranked],
                    "wrong_library": 0,
                    "integrity": True,
                    "latency_ms": (time.monotonic() - start) * 1000,
                }
            )
        report["ablations"]["whole_parent_bm25"] = metrics(traces)
        report["traces"]["whole_parent_bm25"] = traces
        report["gpu_inference"] = r.models.metrics
        report["limitations"] = [
            "候选标注未经过领域专家复核，不是正式效果验收。",
            "整篇对照采用 BM25；超长整篇不强行送入定长 Dense 模型。",
            "Recall@20 受融合后20个Child、同父最多2个候选预算限制；分数不代表跨模式概率。",
            "integrity 检查返回正文与清洗源文本相等；不是对源文档技术正确性的专家判定。",
        ]
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        r.models.close()
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="evals/retrieval-candidates.json")
    parser.add_argument("--report", default="artifacts/rag/retrieval-evaluation.json")
    asyncio.run(main(parser.parse_args()))
