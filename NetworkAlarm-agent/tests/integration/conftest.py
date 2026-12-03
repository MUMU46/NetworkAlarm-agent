"""Shared Phase 1 PostgreSQL isolation, also used by adapter engineering tests."""

import os

import pytest
from pydantic import SecretStr
from sqlalchemy import select, text

from netops.bootstrap import application
from netops.config import Settings
from netops.storage.models import Base, Run


@pytest.fixture
def cfg():
    dsn = os.getenv("TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Use scripts/test.sh to provision a dedicated PostgreSQL test DB")
    assert dsn.split("?", 1)[0].endswith("_test"), "Refuse tests against non-test database"
    return Settings(database_url=SecretStr(dsn), model_mode="fake", rag_mode="exact", rag_index_version="")


@pytest.fixture(autouse=True)
async def clean_test_db(cfg):
    async with application(cfg) as app:
        async with app.sessions() as session:
            ids = list((await session.scalars(select(Run.id))).all())
        for run_id in ids:
            await app.saver.adelete_thread(run_id)
        async with app.sessions.begin() as session:
            await session.execute(text("SET CONSTRAINTS ALL DEFERRED"))
            for table in reversed(Base.metadata.sorted_tables):
                await session.execute(table.delete())
