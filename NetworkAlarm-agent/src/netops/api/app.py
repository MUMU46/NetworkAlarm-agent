from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text

from netops.bootstrap import application
from netops.runtime.service import Conflict, NotFound
from simulator.environment import catalog, scenarios


class NewIncident(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=2, max_length=12000)
    client_request_id: str = Field(min_length=1, max_length=100)
    device_id: str = Field(default="RO002", pattern=r"^[\w.-]+$", max_length=80)
    port: str = Field(default="P1", pattern=r"^[\w./-]+$", max_length=40)
    scenario: str = "fiber"

    @field_validator("scenario")
    @classmethod
    def registered_scenario(cls, value):
        if value not in catalog():
            raise ValueError("Unknown simulator scenario")
        return value


class UserMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1, max_length=12000)
    client_message_id: str = Field(min_length=1, max_length=100)
    request_id: str | None = None
    intent: Literal["feedback", "progress"] = "feedback"
    observed_at: datetime | None = None

    @field_validator("observed_at")
    @classmethod
    def timezone_required(cls, value):
        if value and value.tzinfo is None:
            raise ValueError("observed_at requires timezone")
        return value


@asynccontextmanager
async def lifespan(app):
    async with application() as services:
        app.state.services = services
        yield


app = FastAPI(title="NetOps Agent", version="0.1.0", lifespan=lifespan)


@app.exception_handler(Conflict)
async def conflict(request, exc):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(NotFound)
async def missing(request, exc):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


def runtime(request):
    return request.app.state.services.runtime


@app.get("/api/health")
async def health(request: Request):
    services = request.app.state.services
    async with services.engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
        vector = await connection.scalar(text("SELECT extversion FROM pg_extension WHERE extname='vector'"))
    return {
        "status": "ok",
        "database": "postgresql",
        "pgvector": vector,
        "model_mode": services.settings.model_mode,
        "model_name": services.settings.model_name
        if services.settings.model_mode == "openai"
        else "scripted-v1",
        "simulator": "sim-v2 (legacy sim-v1 snapshots supported)",
        "knowledge_version": services.knowledge.version,
        "retrieval_mode": services.settings.rag_mode,
        "index_version": services.settings.rag_index_version,
    }


@app.get("/api/scenarios")
async def list_scenarios():
    return scenarios()


@app.post("/api/incidents", status_code=202)
async def create(body: NewIncident, request: Request):
    return await runtime(request).create(body)


@app.get("/api/sessions")
async def sessions(request: Request):
    return await runtime(request).list_sessions()


@app.get("/api/sessions/{session_id}/messages")
async def messages(session_id: str, request: Request, after: str | None = None):
    return await runtime(request).messages(session_id, after)


@app.post("/api/sessions/{session_id}/messages", status_code=202)
async def submit(session_id: str, body: UserMessage, request: Request):
    return await runtime(request).submit(session_id, body)


@app.get("/api/runs/{run_id}")
async def run(run_id: str, request: Request):
    return await runtime(request).run_view(run_id)


@app.get("/api/runs/{run_id}/events")
async def events(run_id: str, request: Request, after_seq: int = Query(0, ge=0)):
    return await runtime(request).events(run_id, after_seq)


@app.post("/api/runs/{run_id}/cancel")
async def cancel(run_id: str, request: Request):
    return await runtime(request).cancel(run_id)


@app.get("/api/runs/{run_id}/report")
async def report(run_id: str, request: Request):
    await runtime(request).run_view(run_id)
    return await request.app.state.services.repository.report(run_id)
