import os
from pathlib import Path

import pytest

from app.services.db import make_engine_and_session
from app.services.ranks import RanksStore


@pytest.fixture
async def sessions():
    if not os.getenv("TEST_DATABASE_URL"):
        pytest.skip("Set TEST_DATABASE_URL to an isolated migrated PostgreSQL database")
    engine, maker = make_engine_and_session(os.environ["TEST_DATABASE_URL"])
    try:
        yield maker
    finally:
        await engine.dispose()


@pytest.fixture
async def ranks():
    store = RanksStore()
    await store.load_from_file(Path("data/ranks.json"))
    return store
