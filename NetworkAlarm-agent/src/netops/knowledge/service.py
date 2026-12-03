"""Thin read-only adapter over the original registry, alarm index and full SOPs."""

import hashlib
import importlib.util
import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from netops.knowledge.schemas import TextRef


class SOPRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    library: str
    sop_id: str
    content_hash: str
    knowledge_version: str


class KnowledgeRequest(BaseModel):
    query: str = ""
    knowledge_kind: Literal["sop", "text", "reference"] = "sop"
    alarm_codes: list[str] = Field(default_factory=list)
    device_model: str | None = None
    sop_ref: SOPRef | None = None
    reference: str | None = None
    text_ref: TextRef | None = None


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class KnowledgeService:
    def __init__(self, root: Path, cfg=None, sessions=None):
        self.root = root
        self.registry = load_module(root / "tools/kb_registry.py", "netops_legacy_registry")
        self.rules = load_module(root / "tools/sop_diagnose.py", "netops_legacy_diagnose")
        self.index = json.loads((root / "tools/sop_graph/alarm_index.json").read_text())
        self.files = {}
        self.source_hashes = {}
        digest = hashlib.sha256()
        for lib in self.registry.LIBS:
            for path in sorted((root / lib["graph"]).glob("SOP-*.json")):
                data = path.read_bytes()
                h = hashlib.sha256(data).hexdigest()
                self.files[(lib["tag"], path.stem)] = (path, h)
                digest.update(f"{lib['tag']}:{path.stem}:{h}".encode())
        # Include the actual index and routing code in the snapshot identity.
        for path in [
            root / "tools/kb_registry.py",
            root / "tools/sop_diagnose.py",
            root / "tools/sop_graph/alarm_index.json",
        ]:
            digest.update(path.read_bytes())
        for lib in self.registry.LIBS:
            for path in sorted((root / lib["vault"] / "02-告警处理").glob("*.md")):
                digest.update(str(path.relative_to(root)).encode())
                digest.update(path.read_bytes())
        # Full whitelist plus direct-only SOP source identities; no recursive ingestion.
        from netops.knowledge.ingestion import WHITELIST

        for lib in self.registry.LIBS:
            for directory in [*WHITELIST, lib["md_dir"]]:
                for path in sorted((root / lib["vault"] / directory).glob("*.md")):
                    digest.update(str(path.relative_to(root)).encode())
                    digest.update(path.read_bytes())
                    self.source_hashes[path] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.version = digest.hexdigest()
        self.cfg = cfg
        self.retrieval = None
        if cfg is not None and sessions is not None and cfg.rag_mode != "exact":
            from netops.knowledge.retrieval import Retrieval

            self.retrieval = Retrieval(cfg, sessions, self)

    def lookup(self, alarm_code, library=None):
        code = alarm_code.strip().upper()
        ids = self.index["alarms"].get(code, [])
        return [
            SOPRef(library=tag, sop_id=sop, content_hash=h, knowledge_version=self.version).model_dump()
            for (tag, sop), (_, h) in self.files.items()
            if sop in ids and (library is None or tag == library)
        ]

    def get_sop(self, ref):
        ref = SOPRef.model_validate(ref)
        item = self.files.get((ref.library, ref.sop_id))
        if item is None or item[1] != ref.content_hash or ref.knowledge_version != self.version:
            raise ValueError("SOP missing or knowledge snapshot changed")
        content = item[0].read_bytes()
        if hashlib.sha256(content).hexdigest() != item[1]:
            raise ValueError("SOP changed after knowledge snapshot initialization")
        return json.loads(content)

    def get_step(self, ref, step_id):
        graph = self.get_sop(ref)
        nodes = {s["id"]: s for s in graph.get("steps", [])}
        nodes.update(graph.get("subflows", {}))
        if step_id not in nodes:
            raise ValueError(f"Unknown SOP step: {step_id}")
        return nodes[step_id]

    def resolve_reference(self, parent, reference):
        graph = self.get_sop(parent)
        nodes = [s["id"] for s in graph.get("steps", [])] + list(graph.get("subflows", {}))
        if reference in nodes:
            return {"kind": "step", "ref": parent, "step": self.get_step(parent, reference)}
        if reference in {"NEXT", "END", "END_ESCALATE", "VERIFY"}:
            return {"kind": "control", "symbol": reference}
        # Explicit cross-SOP identity; never fuzzy match an unresolved reference.
        refs = [
            SOPRef(library=t, sop_id=s, content_hash=h, knowledge_version=self.version).model_dump()
            for (t, s), (_, h) in self.files.items()
            if s == reference and t == parent["library"]
        ]
        if not refs:
            return {"kind": "unresolved", "reference": reference}
        return {"kind": "sop", "refs": refs, "return_to": parent}

    def search(self, request: KnowledgeRequest):
        if request.sop_ref:
            ref = request.sop_ref.model_dump()
            if request.reference:
                resolved = self.resolve_reference(ref, request.reference)
                refs = resolved.get("refs", [])
                if resolved["kind"] == "step":
                    refs = [resolved["ref"]]
                return {"route": "reference", "result": resolved, "refs": refs}
            return {"route": "sop_id", "refs": [ref]}
        library = self.registry.resolve_lib(request.device_model)
        codes = request.alarm_codes or re.findall(
            r"(?<![A-Z0-9_])[A-Z][A-Z0-9_]+(?![A-Z0-9_])", request.query.upper()
        )
        direct = [
            SOPRef(library=t, sop_id=s, content_hash=h, knowledge_version=self.version).model_dump()
            for (t, s), (_, h) in self.files.items()
            if s == request.query.strip() and (not library or t == library)
        ]
        refs = direct or [ref for code in codes for ref in self.lookup(code, library)]
        return {
            "route": "exact" if library else "unscoped_candidates",
            "refs": list({(r["library"], r["sop_id"]): r for r in refs}.values()),
            "applicable": library is not None,
            "limitations": None if library else "Device library unresolved; confirm applicability before use",
        }

    def get_sop_section(self, ref, section_id):
        from netops.knowledge.ingestion import digest, sections

        self.get_sop(ref)  # Check version, source hash and scope first.
        lib = self.registry.lib_by_tag(ref["library"])
        path = self.root / lib["vault"] / lib["md_dir"] / (ref["sop_id"] + ".md")
        if not path.is_file():
            raise ValueError("Direct SOP Markdown source missing")
        if self.source_hashes.get(path) != digest(path.read_bytes()):
            raise ValueError("Direct SOP Markdown source changed after snapshot")
        content = path.read_text(encoding="utf-8-sig")
        available = dict(sections(content))
        if section_id not in available:
            raise ValueError("Unknown Markdown section; available: " + ", ".join(available))
        return {
            "ref": ref,
            "section_id": section_id,
            "source_path": path.relative_to(self.root).as_posix(),
            "content_hash": digest(path.read_bytes()),
            "text": available[section_id],
        }

    async def get_parent(self, ref):
        if self.retrieval is None:
            raise ValueError("Text index is not configured")
        return await self.retrieval.parent(ref)

    async def asearch(self, request):
        try:
            return await self._asearch(request)
        except ValueError as exc:
            # A malformed knowledge address is an action result, not checkpoint
            # ambiguity. It is explicit and bounded by existing action budgets.
            return {
                "route": "invalid_reference",
                "refs": [],
                "status": "FAILED",
                "error_type": type(exc).__name__,
                "limitations": str(exc),
            }

    async def _asearch(self, request):
        if request.text_ref:
            parent = await self.get_parent(request.text_ref.model_dump())
            if request.reference:
                from netops.knowledge.ingestion import sections

                if not request.reference.startswith("section:"):
                    raise ValueError("Text references require explicit section:<id>")
                section_id = request.reference[8:]
                if section_id not in dict(sections(parent["text"])):
                    raise ValueError("Unknown parent section")
                return {
                    "route": "parent_section",
                    "refs": [],
                    "text_refs": [parent["ref"]],
                    "status": "OK",
                    "section_refs": [
                        {"kind": "text_section", "text_ref": parent["ref"], "section_id": section_id}
                    ],
                }
            return {
                "route": "parent_id",
                "refs": [],
                "text_refs": [parent["ref"]],
                "parents": [parent],
                "status": "OK",
            }
        if request.sop_ref and request.reference and request.reference.startswith("section:"):
            section = self.get_sop_section(request.sop_ref.model_dump(), request.reference[8:])
            return {
                "route": "sop_md_section",
                "refs": [section["ref"]],
                "status": "OK",
                "section_refs": [{k: v for k, v in section.items() if k != "text"}],
            }
        exact = self.search(request)
        # Explicit identities and known alarm codes are deterministic, including a miss.
        explicit_code = (
            request.alarm_codes
            or re.findall(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]+\b", request.query)
            or any(self.lookup(c) for c in re.findall(r"[A-Z][A-Z0-9_]+", request.query.upper()))
        )
        if request.sop_ref or explicit_code or exact["refs"] or request.knowledge_kind != "text":
            return exact
        library = self.registry.resolve_lib(request.device_model)
        if not library:
            return {
                "route": "unscoped_candidates",
                "refs": [],
                "status": "SCOPE_REQUIRED",
                "applicable": False,
                "limitations": "Confirm equipment model before semantic retrieval",
            }
        if self.retrieval is None:
            return {
                "route": "unavailable",
                "refs": [],
                "status": "UNAVAILABLE",
                "limitations": "Semantic index is not configured; exact access remains available",
            }
        try:
            return await self.retrieval.search(request.query, library)
        except Exception as exc:
            return {
                "route": self.cfg.rag_mode,
                "refs": [],
                "status": "FAILED",
                "limitations": str(exc),
                "error_type": type(exc).__name__,
            }

    def initial_hypotheses(self, codes, device_model, entity):
        _, scores = self.rules.diagnose(self.index, codes)
        library = self.registry.resolve_lib(device_model)
        hypotheses = []
        if not library:
            return hypotheses
        for scored in scores:
            for ref in self.lookup(scored["alarm"], library)[:1]:
                lib = self.registry.lib_by_tag(library)
                md = self.root / lib["vault"] / "02-告警处理" / f"{scored['alarm']}.md"
                text = md.read_text() if md.exists() else ""
                section = (
                    text.split("## 可能原因", 1)[-1].split("\n## ", 1)[0] if "## 可能原因" in text else ""
                )
                causes = [re.sub(r"\s+", " ", c).strip(" 。\n") for c in re.split(r"\n-\s*", section)[1:]]
                for cause in causes:
                    hypotheses.append(
                        {
                            "id": hashlib.sha256((ref["sop_id"] + cause).encode()).hexdigest()[:12],
                            "cause": cause,
                            "target_entity": entity,
                            "status": "CANDIDATE",
                            "supporting_evidence": [],
                            "contradicting_evidence": [],
                            "missing_observations": [],
                            "sop_refs": [ref],
                            "prior": scored["score"],
                        }
                    )
        return hypotheses
