"""Explicit corpus policy; deterministic structure views, never token windows."""

import hashlib
import re
from collections import Counter

POLICY = "md-parents-v2"
WHITELIST = {
    "02-告警处理": "alarm",
    "03-性能处理": "performance",
    "01-告警信号流": "signal_flow",
    "04-附录": "appendix",
}


def digest(value):
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def clean(text):
    # Only proven layout artifacts. No semantic rewriting or table stripping.
    return re.sub(r"➔步\s*\n\s*骤", "➔步骤", text).replace("\r\n", "\n").strip()


def sections(text):
    starts = list(re.finditer(r"(?m)^(?:#{1,6} +(.+)|((?:操作步骤|处理步骤)[（(][^\n）)]+[）)]))$", text))
    if not starts:
        return [("document", text)]
    result = []
    if starts[0].start():
        result.append(("preamble", text[: starts[0].start()].strip()))
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        result.append((f"h{i}:{(m[1] or m[2]).strip()}", text[m.start() : end].strip()))
    return [(a, b) for a, b in result if b]


def scan(knowledge):
    docs, manifest, counts = [], [], Counter()
    for lib in knowledge.registry.LIBS:
        vault = knowledge.root / lib["vault"]
        for directory, kind in WHITELIST.items():
            for path in sorted((vault / directory).glob("*.md")):
                raw = path.read_bytes()
                rel = path.relative_to(knowledge.root).as_posix()
                # SOP documents are excluded even if copied into a whitelisted directory.
                if path.stem.startswith("SOP-"):
                    counts["excluded_sop_in_whitelist"] += 1
                    manifest.append({"path": rel, "hash": digest(raw), "policy": "excluded_sop"})
                    continue
                text = clean(raw.decode("utf-8-sig"))
                h = digest(raw)
                codes = [path.stem.upper()] if kind in {"alarm", "performance"} else []
                refs = knowledge.lookup(path.stem, lib["tag"]) if kind == "alarm" else []
                docs.append(
                    {
                        "library": lib["tag"],
                        "kind": kind,
                        "codes": codes,
                        "source_path": rel,
                        "content_hash": h,
                        "text": text,
                        "sop_refs": refs,
                    }
                )
                manifest.append({"path": rel, "hash": h, "policy": "included", "kind": kind})
                counts[f"included:{lib['tag']}:{kind}"] += 1
        for path in sorted((vault / lib["md_dir"]).glob("*.md")):
            rel = path.relative_to(knowledge.root).as_posix()
            manifest.append({"path": rel, "hash": digest(path.read_bytes()), "policy": "direct_sop_md_only"})
            counts["excluded_sop_md"] += 1
        for path in sorted((knowledge.root / lib["graph"]).glob("SOP-*.json")):
            manifest.append(
                {
                    "path": path.relative_to(knowledge.root).as_posix(),
                    "hash": digest(path.read_bytes()),
                    "policy": "structured_json_only",
                }
            )
            counts["excluded_sop_json"] += 1
    return docs, manifest, dict(counts)


def make_units(doc, length, max_view_tokens=800):
    text = doc["text"]
    base = {k: v for k, v in doc.items() if k != "text"}

    def identity(anchor):
        return digest(doc["library"] + ":" + doc["source_path"] + ":" + anchor)[:32]

    def rank(body, section):
        return f"庫 {doc['library']} 種類 {doc['kind']} 代碼 {' '.join(doc['codes'])} 章節 {section}\n{body}"

    full = rank(text, "document")
    parent_id = identity("document")
    # Short alarm/performance: precisely one row, no duplicated parent body.
    if length(full) <= max_view_tokens:
        return [
            {
                **base,
                "unit_id": parent_id,
                "parent_id": parent_id,
                "record_kind": "both",
                "section": "document",
                "body_text": text,
                "ranking_text": full,
                "coverage": "whole_document",
            }
        ]
    # A complete long document is the conservative Parent. Headings / complete
    # paragraphs / list steps are scoring views, never authoritative fragments.
    units = [
        {
            **base,
            "unit_id": parent_id,
            "parent_id": parent_id,
            "record_kind": "parent",
            "section": "document",
            "body_text": text,
            "ranking_text": None,
            "coverage": "whole_document",
        }
    ]
    for anchor, body in sections(text):
        atoms = [body]
        if length(rank(body, anchor)) > max_view_tokens:
            # Natural paragraphs; keep tables and multi-line conditional steps atomic.
            atoms = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
        for i, atom in enumerate(atoms):
            view = rank(atom, anchor)
            coverage = (
                "whole_section" if len(atoms) == 1 else f"paragraph:{i}; parent contains reference closure"
            )
            if length(view) > max_view_tokens:
                # No silent tokenizer truncation. A long indivisible operation is
                # discoverable by its explicit title/code view; the whole Parent returns.
                view = rank(anchor + "\n" + doc["source_path"], anchor)
                coverage = "metadata_only; indivisible section exceeds scorer limit"
            if length(view) > max_view_tokens:
                raise ValueError("Metadata itself exceeds ranking limit")
            unit_id = identity(f"{anchor}:view:{i}")
            units.append(
                {
                    **base,
                    "unit_id": unit_id,
                    "parent_id": parent_id,
                    "record_kind": "child",
                    "section": anchor,
                    "body_text": None,
                    "ranking_text": view,
                    "coverage": coverage,
                }
            )
    # Identical metadata-only views should not occupy repeated ranking slots.
    unique = {}
    result = []
    for u in units:
        k = (u["parent_id"], u["ranking_text"])
        if u["record_kind"] == "parent" or k not in unique:
            result.append(u)
            unique[k] = True
    return result


def validate_units(units):
    rows = {u["unit_id"]: u for u in units}
    if len(rows) != len(units):
        raise ValueError("Duplicate unit identity")
    for u in units:
        p = rows.get(u["parent_id"])
        if (
            not p
            or p["library"] != u["library"]
            or p["record_kind"] not in {"parent", "both"}
            or p["content_hash"] != u["content_hash"]
            or p["source_path"] != u["source_path"]
        ):
            raise ValueError("Orphan/cross-library/hash-mismatched Parent")
        if u["record_kind"] == "child" and u["body_text"] is not None:
            raise ValueError("Child cannot duplicate Parent body")
        if u["record_kind"] == "parent" and u["ranking_text"] is not None:
            raise ValueError("Parent-only cannot be scored")
