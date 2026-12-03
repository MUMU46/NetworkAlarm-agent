"""Short wire selectors; authoritative versioned references remain in State/Store."""

import hashlib
import json
from copy import deepcopy


def selector(ref):
    return "s" + hashlib.sha256(json.dumps(ref, sort_keys=True).encode()).hexdigest()[:10]


def wire_payload(payload):
    refs = payload.get("knowledge_refs", [])
    identities = {selector(r): r for r in refs if isinstance(r, dict) and "content_hash" in r}

    def project(value):
        if isinstance(value, dict):
            if {"sop_id", "library", "content_hash", "knowledge_version"} <= value.keys():
                return selector(value)
            return {k: project(v) for k, v in value.items()}
        if isinstance(value, list):
            return [project(v) for v in value]
        return value

    result = project(payload)
    if identities:
        result["sop_selectors"] = [
            {"id": key, "library": ref["library"], "sop_id": ref["sop_id"]} for key, ref in identities.items()
        ]
    return result


def resolve_decision(decision, refs):
    lookup = {selector(ref): ref for ref in refs}
    proposal = decision.model_dump()

    def walk(value):
        if isinstance(value, dict):
            if isinstance(value.get("ref"), str):
                key = value["ref"]
                if key not in lookup:
                    raise ValueError("Unknown SOP selector; choose an existing sop_selectors.id")
                value["ref"] = deepcopy(lookup[key])
            for v in value.values():
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)

    walk(proposal)
    return type(decision).model_validate(proposal)
