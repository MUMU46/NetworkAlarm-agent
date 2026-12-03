"""One lazy Sentence Transformers adapter; no downloads or silent device changes."""

import asyncio
import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


class InferenceUnavailable(RuntimeError):
    pass


def _file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def snapshot_identity(path):
    path = Path(path)
    if not path.is_dir() or not (path / "config.json").is_file():
        raise InferenceUnavailable("Configured local model snapshot is incomplete")
    weights = [p for p in path.iterdir() if p.suffix in {".bin", ".safetensors"}]
    if not weights or not (path / "tokenizer.json").is_file():
        raise InferenceUnavailable("Configured model weights/tokenizer are missing")
    # Complete weight hashes, not stat-only caching: some deployment filesystems
    # do not advance timestamps on rapid same-size writes. Also keep HF blob identity.
    records = []
    for p in sorted(weights):
        stat = p.stat()
        sha = _file_hash(p.resolve())
        records.append((p.name, p.resolve().name, stat.st_size, sha))
    records += [
        (n, hashlib.sha256((path / n).read_bytes()).hexdigest())
        for n in ("config.json", "tokenizer.json", "tokenizer_config.json")
        if (path / n).is_file()
    ]
    manifest = path / "netops-model-manifest.json"
    if manifest.is_file():
        records.append(("manifest", hashlib.sha256(manifest.read_bytes()).hexdigest()))
    return {
        "revision": path.name,
        "identity": hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest(),
    }


class LazyModels:
    def __init__(self, cfg):
        self.cfg = cfg
        self.encoder = self.reranker = self.tokenizer = None
        self.lock = threading.Lock()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="netops-gpu")
        self.poisoned = False
        self.metrics = []

    def _device(self):
        import torch

        if self.cfg.inference_device == "cpu":
            return "cpu"
        if self.cfg.inference_device != "cuda" or not torch.cuda.is_available():
            raise InferenceUnavailable("Configured CUDA device unavailable; no CPU fallback")
        device = f"cuda:{self.cfg.cuda_device}"
        props = torch.cuda.get_device_properties(device)
        if self.cfg.cuda_device_uuid and str(props.uuid).removeprefix(
            "GPU-"
        ) != self.cfg.cuda_device_uuid.removeprefix("GPU-"):
            raise InferenceUnavailable(
                "CUDA index does not match configured GPU UUID; no automatic relocation"
            )
        return device

    def length(self, text):
        if self.tokenizer is None:
            from transformers import AutoTokenizer

            snapshot_identity(self.cfg.embedding_model_path)
            self.tokenizer = AutoTokenizer.from_pretrained(
                self.cfg.embedding_model_path, local_files_only=True
            )
        return len(self.tokenizer(text, truncation=False, add_special_tokens=True)["input_ids"])

    def _load(self, rerank=False):
        import torch
        from sentence_transformers import CrossEncoder, SentenceTransformer

        device = self._device()
        with self.lock:
            if rerank and self.reranker is None:
                snapshot_identity(self.cfg.reranker_model_path)
                self.reranker = CrossEncoder(
                    self.cfg.reranker_model_path,
                    device=device,
                    max_length=self.cfg.rerank_max_length,
                    local_files_only=True,
                    automodel_args={
                        "torch_dtype": torch.float16
                        if device != "cpu" and self.cfg.model_use_fp16
                        else torch.float32
                    },
                    default_activation_function=torch.nn.Identity(),
                )
                if device != "cpu" and self.cfg.model_use_fp16:
                    self.reranker.model.half()
                self.reranker.model.eval()
            elif not rerank and self.encoder is None:
                snapshot_identity(self.cfg.embedding_model_path)
                self.encoder = SentenceTransformer(
                    self.cfg.embedding_model_path,
                    device=device,
                    local_files_only=True,
                    model_kwargs={
                        "torch_dtype": torch.float16
                        if device != "cpu" and self.cfg.model_use_fp16
                        else torch.float32
                    },
                )
                self.encoder.max_seq_length = self.cfg.embedding_max_length
                if device != "cpu" and self.cfg.model_use_fp16:
                    self.encoder.half()
                self.encoder.eval()
        return self.reranker if rerank else self.encoder

    def _infer(self, kind, values):
        import numpy as np
        import torch

        start = time.monotonic()
        device = self._device()
        if device != "cpu":
            torch.cuda.reset_peak_memory_stats(device)
        cold = (self.encoder if kind == "encode" else self.reranker) is None
        model = self._load(kind == "score")
        if kind == "encode":
            if any(self.length(t) > self.cfg.embedding_max_length for t in values):
                raise InferenceUnavailable(
                    "Embedding input exceeds tokenizer limit; regenerate structured scoring views"
                )
        else:
            for query, doc in values:
                pair = model.tokenizer(query, doc, truncation=False, add_special_tokens=True)["input_ids"]
                if len(pair) > self.cfg.rerank_max_length:
                    raise InferenceUnavailable("Rerank pair exceeds tokenizer limit; no silent truncation")
        batch = self.cfg.embedding_batch_size if kind == "encode" else self.cfg.rerank_batch_size
        for attempt in range(2):
            try:
                with torch.inference_mode():
                    if kind == "encode":
                        out = model.encode(
                            values,
                            batch_size=batch,
                            normalize_embeddings=True,
                            convert_to_numpy=True,
                            show_progress_bar=False,
                        )
                    else:
                        out = model.predict(
                            values, batch_size=batch, show_progress_bar=False, convert_to_numpy=True
                        )
                break
            except torch.cuda.OutOfMemoryError:
                if attempt or batch <= 1:
                    raise InferenceUnavailable("GPU OOM after bounded batch reduction") from None
                batch = max(1, batch // 2)
                with torch.cuda.device(device):
                    torch.cuda.empty_cache()
        out = np.asarray(out, dtype=np.float32)
        if not np.isfinite(out).all():
            raise InferenceUnavailable("Non-finite model output")
        if kind == "encode" and (
            out.shape != (len(values), 1024) or (np.linalg.norm(out, axis=1) == 0).any()
        ):
            raise InferenceUnavailable("Invalid dense vector shape/norm")
        self.metrics.append(
            {
                "kind": kind,
                "cold": cold,
                "device": device,
                "dtype": "fp16" if device != "cpu" and self.cfg.model_use_fp16 else "fp32",
                "batch": batch,
                "items": len(values),
                "latency_ms": round((time.monotonic() - start) * 1000, 2),
                "peak_memory_bytes": torch.cuda.max_memory_allocated(device) if device != "cpu" else 0,
                "reserved_memory_bytes": torch.cuda.memory_reserved(device) if device != "cpu" else 0,
                "gpu_uuid": str(torch.cuda.get_device_properties(device).uuid) if device != "cpu" else None,
            }
        )
        return out.tolist()

    async def run(self, kind, values):
        if self.poisoned:
            raise InferenceUnavailable("GPU inference timed out previously; restart this Worker")
        future = asyncio.get_running_loop().run_in_executor(self.executor, self._infer, kind, values)
        try:
            return await asyncio.wait_for(asyncio.shield(future), self.cfg.rag_model_timeout_seconds)
        except TimeoutError:
            self.poisoned = True
            future.add_done_callback(lambda f: f.exception() if not f.cancelled() else None)
            raise InferenceUnavailable(
                "GPU inference timeout; underlying job not cancelled, Worker requires restart"
            ) from None

    async def encode(self, texts):
        return await self.run("encode", texts)

    async def score(self, pairs):
        return await self.run("score", pairs)

    def close(self):
        self.executor.shutdown(wait=False, cancel_futures=True)
