from contextlib import asynccontextmanager
from types import SimpleNamespace

from netops.agent.graph import build_graph
from netops.agent.model import OpenAIModel
from netops.config import settings
from netops.knowledge.service import KnowledgeService
from netops.runtime.service import RuntimeService
from netops.storage.database import checkpointer, database
from netops.storage.repository import Repository
from netops.tools.gateway import ToolGateway
from simulator.fake_model import FakeModel


@asynccontextmanager
async def application(settings_override=None, *, model_transport=None):
    cfg = settings_override or settings()
    if cfg.model_mode == "fake" and cfg.planner_strategy != "current":
        raise ValueError("Fake is a scripted current-policy demo; policy comparisons require openai mode or HTTP stubs")
    engine, sessions = database(cfg.dsn)
    knowledge = KnowledgeService(cfg.kb_root, cfg, sessions)
    repository = Repository(sessions, cfg.evidence_ttl_seconds)
    model = (
        FakeModel() if cfg.model_mode == "fake" else OpenAIModel(cfg, repository, transport=model_transport)
    )
    tools = ToolGateway(repository, cfg.tool_timeout_seconds)
    try:
        if knowledge.retrieval is not None:
            await knowledge.retrieval.validate()
        async with checkpointer(cfg.dsn) as saver:
            graph = build_graph(model, knowledge, tools, repository, cfg, saver)
            runtime = RuntimeService(repository, graph, knowledge, cfg)
            yield SimpleNamespace(
                settings=cfg,
                engine=engine,
                sessions=sessions,
                knowledge=knowledge,
                repository=repository,
                graph=graph,
                saver=saver,
                runtime=runtime,
            )
    finally:
        if knowledge.retrieval is not None:
            knowledge.retrieval.models.close()
        await engine.dispose()
