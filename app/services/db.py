from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


def make_engine_and_session(dsn: str):
    engine = create_async_engine(
        dsn,
        hide_parameters=True,
        pool_size=10,
        max_overflow=20,
        pool_timeout=30,
        pool_pre_ping=True,
    )

    async_session = async_sessionmaker(engine, expire_on_commit=False)
    return engine, async_session
