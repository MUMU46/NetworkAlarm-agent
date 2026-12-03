from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


def database(dsn):
    url = dsn.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_async_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 5})
    return engine, async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def checkpointer(dsn):
    async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
        yield saver
