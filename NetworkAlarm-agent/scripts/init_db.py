import asyncio

from netops.config import settings
from netops.storage.database import checkpointer


async def main():
    async with checkpointer(settings().dsn) as saver:
        await saver.setup()
    print("Official PostgreSQL checkpointer migrations complete")


asyncio.run(main())
