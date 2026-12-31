import asyncio
import json
from pathlib import Path

import pytest

from loyo.services.catalog import Catalog


async def test_catalog_reload(tmp_path):
    path = tmp_path / "catalog.json"
    raw = await asyncio.to_thread(Path("data/catalog.json").read_bytes)
    path.write_bytes(raw)
    catalog = Catalog(path)
    await catalog.reload()
    assert path.read_bytes() == raw
    assert catalog.nodes["p_iphone_17"]["parent_id"] == "phones"
    root = catalog.root
    for changes in (
        {"price": -1},
        {"price": True},
        {"id": "root"},
        {"id": "я" * 32},
        {"type": "unknown"},
    ):
        data = json.loads(raw)
        data["items"][0]["items"][0].update(changes)
        path.write_text(json.dumps(data))
        with pytest.raises(ValueError):
            await catalog.reload()
        assert catalog.root is root
    path.write_text('{"id":"shop","title":"Shop","items":[]}')
    await catalog.reload()
    assert list(catalog.nodes) == ["shop"]
