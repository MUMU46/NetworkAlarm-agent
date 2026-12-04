from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
VERSION = "phase2e-harness-v3"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    database_url: SecretStr = SecretStr("postgresql://netops:netops_dev_local@127.0.0.1:5432/netops")
    knowledge_root: Path = Path("..")
    model_mode: str = "fake"
    planner_strategy: str = "current"
    tool_batch_size: int = 1
    model_base_url: str = "https://api.deepseek.com"
    model_api_key: SecretStr = SecretStr("")
    model_name: str = "deepseek-flash"
    model_timeout_seconds: float = 45
    model_request_attempts: int = 2
    model_max_tokens: int = 4096
    model_thinking: bool = False
    max_model_calls: int = 60
    model_context_window: int = 0
    context_input_cap: int = 20000
    context_safety_margin: int = 1024
    context_policy: str = "context-v3"
    tool_timeout_seconds: float = 8
    max_decisions: int = 25
    max_actions: int = 30
    evidence_ttl_seconds: int = 900
    worker_poll_seconds: float = 0.5
    embedding_model_path: str = ""
    reranker_model_path: str = ""
    model_cache_dir: str = ""
    inference_device: str = "cpu"
    cuda_device: int = 0
    cuda_device_uuid: str = ""
    rag_mode: str = "exact"
    rag_index_version: str = ""
    rag_allow_degraded: bool = False
    model_use_fp16: bool = True
    embedding_batch_size: int = 8
    rerank_batch_size: int = 4
    embedding_max_length: int = 2048
    rerank_max_length: int = 1024
    rag_top_k: int = 5
    rag_model_timeout_seconds: float = 120

    @field_validator("tool_batch_size")
    @classmethod
    def valid_batch_size(cls, value):
        if value not in {1, 2, 3}:
            raise ValueError("TOOL_BATCH_SIZE must be 1, 2 or 3")
        return value

    @field_validator("planner_strategy")
    @classmethod
    def valid_strategy(cls, value):
        if value not in {"current", "react", "lightweight"}:
            raise ValueError("PLANNER_STRATEGY must be current, react or lightweight")
        return value

    @field_validator("rag_mode")
    @classmethod
    def valid_rag_mode(cls, value):
        if value not in {"exact", "bm25", "dense", "hybrid", "hybrid_rerank"}:
            raise ValueError("Unknown RAG_MODE")
        return value

    @field_validator("model_mode")
    @classmethod
    def check_mode(cls, value):
        if value not in {"fake", "openai"}:
            raise ValueError("MODEL_MODE must be fake or openai")
        return value

    @field_validator("model_request_attempts")
    @classmethod
    def bounded_attempts(cls, value):
        if not 1 <= value <= 3:
            raise ValueError("MODEL_REQUEST_ATTEMPTS must be between 1 and 3")
        return value

    @field_validator("model_timeout_seconds")
    @classmethod
    def bounded_timeout(cls, value):
        if not 0 < value <= 180:
            raise ValueError("MODEL_TIMEOUT_SECONDS must be in (0, 180]")
        return value

    @field_validator("model_max_tokens", "max_model_calls")
    @classmethod
    def positive(cls, value):
        if value < 1:
            raise ValueError("Model limits must be positive")
        return value

    @field_validator("model_base_url")
    @classmethod
    def safe_base_url(cls, value):
        from urllib.parse import urlparse

        parsed = urlparse(value)
        if (
            parsed.scheme not in {"https", "http"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("MODEL_BASE_URL must be an HTTP(S) URL without credentials/query/fragment")
        if parsed.scheme != "https" and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Remote model endpoints require HTTPS")
        return value.rstrip("/")

    @property
    def kb_root(self):
        return (ROOT / self.knowledge_root).resolve()

    @property
    def dsn(self):
        return self.database_url.get_secret_value()


@lru_cache
def settings():
    return Settings()


def version_manifest(config, knowledge_version):
    import hashlib
    import json

    from netops.agent.actions import Decision
    from netops.agent.policy import output_type, system_prompt
    from netops.tools.gateway import tool_schemas

    def digest(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    manifest = {
        "code": VERSION,
        "planner_strategy": config.planner_strategy,
        "tool_batch_size": config.tool_batch_size,
        "simulator_data": digest(
            [
                (name, (ROOT / "simulator/data" / name).read_text())
                for name in ("topologies.json", "scenarios.json")
            ]
        ),
        "knowledge": knowledge_version,
        "model": "fake:scripted-v1"
        if config.model_mode == "fake"
        else f"openai-compatible:{config.model_base_url}:{config.model_name}",
        "model_name": config.model_name if config.model_mode == "openai" else "scripted-v1",
        "prompt": digest(
            [
                system_prompt(config.planner_strategy),
                Decision.model_json_schema(),
                output_type(config.planner_strategy).model_json_schema(),
            ]
        ),
        "tools": digest(tool_schemas()),
        "limits": {
            "decisions": config.max_decisions,
            "actions": config.max_actions,
            "evidence_ttl_seconds": config.evidence_ttl_seconds,
            "model_calls": config.max_model_calls,
        },
        "generation": {
            "max_tokens": config.model_max_tokens,
            "thinking": config.model_thinking,
            "timeout_seconds": config.model_timeout_seconds,
            "request_attempts": config.model_request_attempts,
        },
        "context": {
            "policy": config.context_policy,
            "input_cap": config.context_input_cap,
            "window": config.model_context_window,
            "margin": config.context_safety_margin,
        },
        "retrieval": {
            "mode": config.rag_mode,
            "index_version": config.rag_index_version,
            "allow_degraded": config.rag_allow_degraded,
        },
    }
    if config.rag_mode in {"dense", "hybrid", "hybrid_rerank"}:
        from netops.knowledge.models import snapshot_identity

        manifest["retrieval"]["embedding"] = snapshot_identity(config.embedding_model_path)
        manifest["retrieval"]["embedding_max_length"] = config.embedding_max_length
        manifest["retrieval"]["fp16"] = config.model_use_fp16
        if config.rag_mode == "hybrid_rerank":
            manifest["retrieval"]["reranker"] = snapshot_identity(config.reranker_model_path)
            manifest["retrieval"]["rerank_max_length"] = config.rerank_max_length
        manifest["retrieval"]["top_k"] = config.rag_top_k
    return {**manifest, "agent_version": VERSION + ":" + digest(manifest)[:16]}
