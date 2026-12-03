"""Explicit one-time missing-model download, pinned BAAI ModelScope mirror.

HF direct networking is unavailable on this host. No runtime download fallback.
Each mirrored file is checked against the pinned repository SHA256 manifest.
"""

import argparse
import hashlib
import json
from pathlib import Path

import httpx

REVISION = "e099d4b9cdbd291b1569d416f19aaa6523570bc3"
BASE = "https://modelscope.cn/api/v1/models/BAAI/bge-reranker-v2-m3"
FILES = {
    "config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "sentencepiece.bpe.model",
    "model.safetensors",
    "README.md",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--destination",
        type=Path,
        default=Path.home() / ".cache/netops-agent/models/bge-reranker-v2-m3" / REVISION,
    )
    args = parser.parse_args()
    args.destination.mkdir(parents=True, exist_ok=True)
    with httpx.Client(trust_env=False, follow_redirects=True, timeout=120) as client:
        r = client.get(BASE + "/repo/files", params={"Revision": REVISION, "Recursive": "true"})
        r.raise_for_status()
        rows = [f for f in r.json()["Data"]["Files"] if f["Path"] in FILES]
        if not {"config.json", "model.safetensors", "tokenizer.json"} <= {f["Path"] for f in rows}:
            raise RuntimeError("Incomplete pinned model manifest")
        for f in rows:
            path = args.destination / f["Path"]

            def checksum(p):
                h = hashlib.sha256()
                with p.open("rb") as stream:
                    for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                        h.update(block)
                return h.hexdigest()

            if path.exists() and checksum(path) == f["Sha256"]:
                print("REUSED", f["Path"], flush=True)
                continue
            temporary = path.with_suffix(path.suffix + ".partial")
            with client.stream(
                "GET", BASE + "/repo", params={"Revision": REVISION, "FilePath": f["Path"]}
            ) as response:
                response.raise_for_status()
                with temporary.open("wb") as stream:
                    for block in response.iter_bytes(1024 * 1024):
                        stream.write(block)
            if temporary.stat().st_size != f["Size"] or checksum(temporary) != f["Sha256"]:
                raise RuntimeError("Model file integrity mismatch: " + f["Path"])
            temporary.replace(path)
            print("VERIFIED", f["Path"], f["Size"], flush=True)
        (args.destination / "netops-model-manifest.json").write_text(
            json.dumps({"source": BASE, "revision": REVISION, "files": rows}, ensure_ascii=False, indent=2)
        )
        print("Model:", args.destination, flush=True)


if __name__ == "__main__":
    main()
