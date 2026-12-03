"""Provider-independent conservative estimate of the *serialized* request input.

No tokenizer for DeepSeek Flash is shipped by the provider. UTF-8 bytes / 2.5
plus envelope allowances is deliberately conservative; actual usage is audited
separately. This is an estimate, never a provider-side token guarantee.
"""

import json
import math

POLICY = "context-v3"


class ContextBudgetExceeded(ValueError):
    def __init__(self, diagnostics):
        self.diagnostics = diagnostics
        super().__init__("ContextBudgetExceeded: minimum required context exceeds input budget; narrow scope")


def dumps(value):
    return json.dumps(value, ensure_ascii=False, default=str, separators=(",", ":"))


def messages(prompt, schema, payload):
    from netops.agent.references import wire_payload

    def compact(value):
        if isinstance(value, dict):
            # Descriptions duplicate the controlled system protocol; validation
            # constraints, required fields, defaults and discriminators stay intact.
            return {k: compact(v) for k, v in value.items() if k not in {"title", "description"}}
        if isinstance(value, list):
            return [compact(v) for v in value]
        return value

    return [
        {"role": "system", "content": prompt + "\nJSON schema:\n" + dumps(compact(schema))},
        {"role": "user", "content": dumps(wire_payload(payload))},
    ]


def estimate(messages):
    return math.ceil(len(dumps(messages).encode("utf-8")) / 2.5) + 64 + 12 * len(messages)


def input_limit(cfg):
    window = cfg.model_context_window
    if not window:
        if cfg.model_name == "deepseek-flash" and cfg.model_base_url in {
            "https://api.deepseek.com",
            "https://api.deepseek.com/v1",
        }:
            window = 1_000_000  # Official model-details page, checked 2026-12-03.
        else:
            raise ValueError("MODEL_CONTEXT_WINDOW must be configured for this provider/model")
    limit = min(cfg.context_input_cap, window - cfg.model_max_tokens - cfg.context_safety_margin)
    if limit <= 0:
        raise ValueError("Model window cannot hold output reserve and safety margin")
    return limit
