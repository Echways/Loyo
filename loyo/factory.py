from contextlib import AsyncExitStack, asynccontextmanager

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.base import DefaultKeyBuilder
from aiogram.fsm.storage.redis import RedisStorage
from sqlalchemy import text

from .config import Settings
from .services.catalog import Catalog
from .services.ranks import RanksStore
from .services.receipts import Receipts
from .storage.db import make_engine_and_session
from .telegram.handlers import router


@asynccontextmanager
async def create_app(settings: Settings):
    admins = settings.admin_ids()
    catalog = Catalog(settings.CATALOG_FILE)
    await catalog.reload()
    ranks = RanksStore()
    await ranks.load_from_file(settings.RANKS_FILE)
    async with AsyncExitStack() as stack:
        bot = await stack.enter_async_context(
            Bot(settings.BOT_TOKEN.get_secret_value())
        )
        engine, sessions = make_engine_and_session(settings.DB_DSN.get_secret_value())
        stack.push_async_callback(engine.dispose)
        async with sessions() as session:
            await session.execute(text("SELECT 1 FROM users LIMIT 1"))
        storage = RedisStorage.from_url(
            settings.REDIS_DSN.get_secret_value(),
            key_builder=DefaultKeyBuilder(with_bot_id=True),
            data_ttl=600,
            state_ttl=600,
            connection_kwargs={"socket_connect_timeout": 3, "socket_timeout": 5},
        )
        stack.push_async_callback(storage.close)
        await storage.redis.ping()
        dp = Dispatcher(storage=storage, events_isolation=storage.create_isolation())
        dp.include_router(
            router(
                sessions,
                admins,
                catalog,
                ranks,
                settings.RANKS_FILE,
                storage.redis,
                Receipts(sessions, settings),
            )
        )
        yield bot, dp
