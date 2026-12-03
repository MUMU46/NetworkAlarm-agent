"""Child scoring and exact pgvector search, returning versioned complete Parents."""

import asyncio
import json
import re
import time
from collections import defaultdict

from sqlalchemy import select, text

from netops.knowledge.ingestion import digest
from netops.knowledge.models import InferenceUnavailable, LazyModels, snapshot_identity
from netops.knowledge.schemas import TextRef
from netops.storage.models import KnowledgeIndexVersion, KnowledgeUnit


def tokens(value):
    import jieba

    # Preserve equipment identifiers, alarm codes, units and numeric thresholds.
    return [t.lower() for t in jieba.lcut(value) if t.strip() and re.search(r"\w", t)]


class LexicalIndex:
    def __init__(self, rows):
        from rank_bm25 import BM25Okapi

        self.rows = rows
        self.corpus = [tokens(r.ranking_text) for r in rows]
        self.sets = [set(ts) for ts in self.corpus]
        self.index = BM25Okapi(self.corpus) if rows else None

    def search(self, query, top=60):
        if self.index is None:
            return []
        q = tokens(query)
        scores = self.index.get_scores(q)
        return sorted(
            [(r.unit_id, float(score)) for r, ts, score in zip(self.rows, self.sets, scores) if set(q) & ts],
            key=lambda p: (-p[1], p[0]),
        )[:top]


def bm25(rows, query, top=60):
    return LexicalIndex(rows).search(query, top)


def fuse(rankings, per_parent, parent_of, limit=20):
    scores = defaultdict(float)
    for ranking in rankings:
        for rank, (uid, _) in enumerate(ranking, 1):
            scores[uid] += 1 / (60 + rank)
    selected, counts = [], defaultdict(int)
    for uid, score in sorted(scores.items(), key=lambda p: (-p[1], p[0])):
        pid = parent_of[uid]
        if counts[pid] < per_parent:
            selected.append((uid, score))
            counts[pid] += 1
        if len(selected) >= limit:
            break
    return selected


class Retrieval:
    def __init__(self, cfg, sessions, knowledge):
        self.cfg, self.sessions, self.knowledge = cfg, sessions, knowledge
        self.models = LazyModels(cfg)
        self.cached_rows = {}
        self.lexical_indexes = {}

    async def version(self):
        async with self.sessions() as s:
            row = await s.get(KnowledgeIndexVersion, self.cfg.rag_index_version)
            if row is None or row.status != "READY":
                raise InferenceUnavailable("Configured knowledge index is not READY")
            if row.source_knowledge_version != self.knowledge.version:
                raise InferenceUnavailable("Index source snapshot does not match current knowledge")
            return row

    async def validate(self):
        row = await self.version()
        # Identity reads only local metadata; exact access does not initialize GPU.
        if self.cfg.rag_mode in {"dense", "hybrid", "hybrid_rerank"}:
            if row.config["embedding"] != snapshot_identity(self.cfg.embedding_model_path):
                raise InferenceUnavailable("Embedding model differs from index generation")
            if row.config["embedding_max_length"] != self.cfg.embedding_max_length:
                raise InferenceUnavailable("Embedding preprocessing differs from index generation")
        if self.cfg.rag_mode == "hybrid_rerank":
            snapshot_identity(self.cfg.reranker_model_path)
        return row

    async def rows(self, library):
        await self.version()
        key = (self.cfg.rag_index_version, library)
        if key not in self.cached_rows:
            async with self.sessions() as s:
                self.cached_rows[key] = list(
                    (
                        await s.scalars(
                            select(KnowledgeUnit)
                            .where(
                                KnowledgeUnit.index_version == key[0],
                                KnowledgeUnit.library == library,
                                KnowledgeUnit.record_kind.in_(["child", "both"]),
                            )
                            .order_by(KnowledgeUnit.unit_id)
                        )
                    ).all()
                )
        return self.cached_rows[key]

    async def parent(self, value):
        ref = TextRef.model_validate(value)
        if ref.index_version != self.cfg.rag_index_version or ref.knowledge_version != self.knowledge.version:
            raise ValueError("Text reference belongs to another index/source generation")
        await self.version()
        async with self.sessions() as s:
            row = await s.get(KnowledgeUnit, (ref.index_version, ref.parent_id))
            if (
                row is None
                or row.record_kind not in {"parent", "both"}
                or any(
                    (
                        row.library != ref.library,
                        row.content_hash != ref.content_hash,
                        row.source_path != ref.source_path,
                        row.section != ref.section,
                    )
                )
            ):
                raise ValueError("Parent identity/source mismatch")
            for uid in ref.child_ids:
                child = await s.get(KnowledgeUnit, (ref.index_version, uid))
                if child is None or child.parent_id != ref.parent_id or child.library != ref.library:
                    raise ValueError("Child reference does not belong to Parent")
            path = (self.knowledge.root / row.source_path).resolve()
            if (
                not path.is_relative_to(self.knowledge.root.resolve())
                or not path.is_file()
                or digest(path.read_bytes()) != ref.content_hash
            ):
                raise ValueError("Parent authoritative source missing or changed")
            return {
                "ref": ref.model_dump(),
                "text": row.body_text,
                "sop_refs": row.sop_refs,
                "coverage": row.coverage,
                "kind": row.kind,
            }

    async def search(self, query, library, mode=None, top_k=None):
        started = time.monotonic()
        mode = mode or self.cfg.rag_mode
        if len(query.encode()) > 8000:
            raise ValueError("Retrieval query too large; supply a focused knowledge gap")
        metric_start = len(self.models.metrics)
        rows = await self.rows(library)
        by_id = {r.unit_id: r for r in rows}
        rankings, degradation = [], []
        if mode in {"bm25", "hybrid", "hybrid_rerank"}:
            if library not in self.lexical_indexes:
                self.lexical_indexes[library] = await asyncio.to_thread(LexicalIndex, rows)
            rankings.append(await asyncio.to_thread(self.lexical_indexes[library].search, query))
        if mode in {"dense", "hybrid", "hybrid_rerank"}:
            try:
                vector = (await self.models.encode([query]))[0]
                async with self.sessions() as s:
                    result = await s.execute(
                        text("""SELECT unit_id, 1 - (embedding <=> CAST(:v AS vector)) AS score
                        FROM knowledge_units WHERE index_version=:version AND library=:library
                        AND record_kind IN ('child','both') AND embedding IS NOT NULL
                        ORDER BY embedding <=> CAST(:v AS vector), unit_id LIMIT 60"""),
                        {"v": json.dumps(vector), "version": self.cfg.rag_index_version, "library": library},
                    )
                    rankings.append([(r.unit_id, float(r.score)) for r in result])
            except Exception as exc:
                if not self.cfg.rag_allow_degraded or mode == "dense":
                    raise InferenceUnavailable(f"Dense retrieval failed: {type(exc).__name__}") from exc
                degradation.append("dense_failed; BM25 only")
        parent_of = {uid: r.parent_id for uid, r in by_id.items()}
        candidates = fuse(rankings, 2, parent_of)
        fusion_scores = dict(candidates)
        if mode == "hybrid_rerank" and candidates:
            try:
                scores = await self.models.score([(query, by_id[uid].ranking_text) for uid, _ in candidates])
                candidates = sorted(
                    [(u, float(s)) for (u, _), s in zip(candidates, scores)], key=lambda p: (-p[1], p[0])
                )
            except Exception as exc:
                if not self.cfg.rag_allow_degraded:
                    raise InferenceUnavailable(f"Rerank failed: {type(exc).__name__}") from exc
                degradation.append("rerank_failed; RRF order")
        grouped = {}
        for uid, score in candidates:
            row = by_id[uid]
            hit = {
                "child_id": uid,
                "section": row.section,
                "score": score,
                "rrf_score": fusion_scores[uid],
                "coverage": row.coverage,
            }
            if row.parent_id not in grouped:
                grouped[row.parent_id] = {"row": row, "score": score, "hits": []}
            grouped[row.parent_id]["hits"].append(hit)
        parents = []
        for pid, group in list(grouped.items())[: top_k or self.cfg.rag_top_k]:
            row = group["row"]
            ref = TextRef(
                index_version=self.cfg.rag_index_version,
                parent_id=pid,
                library=library,
                content_hash=row.content_hash,
                knowledge_version=self.knowledge.version,
                source_path=row.source_path,
                section="document",
                child_ids=[h["child_id"] for h in group["hits"]],
            ).model_dump()
            parent = await self.parent(ref)
            parents.append({**parent, "score": group["score"], "hits": group["hits"]})
        return {
            "route": mode,
            "status": "DEGRADED" if degradation else "OK" if parents else "NO_MATCH",
            "parents": parents,
            "text_refs": [p["ref"] for p in parents],
            "refs": [],
            "degradation": degradation,
            "candidate_count": len(candidates),
            "latency_ms": round((time.monotonic() - started) * 1000, 2),
            "index_version": self.cfg.rag_index_version,
            "gpu_metrics": self.models.metrics[metric_start:],
            "pipeline": ["metadata_filter"]
            + (["bm25"] if mode in {"bm25", "hybrid", "hybrid_rerank"} else [])
            + (["bge_m3_dense"] if mode in {"dense", "hybrid", "hybrid_rerank"} else [])
            + ["rrf", "same_parent_cap"]
            + (["cross_encoder_rerank"] if mode == "hybrid_rerank" else [])
            + ["parent_aggregation", "parent_retrieval", "reference_resolution"],
        }
