"""Opt-in local GPU smoke test; never contacts a model hub or LLM provider."""

import argparse
import asyncio
import json
from pathlib import Path

from netops.config import Settings
from netops.knowledge.models import LazyModels, snapshot_identity


async def main(args):
    cfg = Settings()
    models = LazyModels(cfg)
    try:
        values = await models.encode(["光功率正常但仍然存在帧丢失，检查速率配置。"])
        scores = await models.score(
            [("光功率正常但帧丢失", "检查接口速率及配置是否一致"), ("光功率正常但帧丢失", "风扇告警检查电源")]
        )
        if len(values[0]) != 1024 or scores[0] <= scores[1]:
            raise RuntimeError("GPU smoke check failed")
        report = {
            "status": "PASSED_ENGINEERING_SMOKE_NOT_DIAGNOSIS_ACCURACY",
            "dimensions": len(values[0]),
            "scores": scores,
            "embedding": snapshot_identity(cfg.embedding_model_path),
            "reranker": snapshot_identity(cfg.reranker_model_path),
            "metrics": models.metrics,
        }
        path = Path(args.report)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print(json.dumps(report, ensure_ascii=False))
    finally:
        models.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default="artifacts/rag/gpu-probe.json")
    asyncio.run(main(parser.parse_args()))
