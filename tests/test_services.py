import json

import pytest

from loyo.services.ranks import RanksStore


@pytest.mark.asyncio
async def test_load_from_file_orders_ranks(tmp_path):
    data = [
        {"min": "100", "max": "199", "name": "Silver", "cashback": "5"},
        {"min_points": 0, "max_points": 99, "title": "Bronze", "cashback_percent": 0},
        {"min": 200, "max": 999, "name": "Gold", "cashback_percent": 10},
    ]

    p = tmp_path / "ranks.json"
    p.write_text(json.dumps(data, ensure_ascii=False))

    store = RanksStore()

    await store.load_from_file(p)

    ranks = await store.all_ranks()
    assert [r.min_points for r in ranks] == [0, 100, 200]


@pytest.mark.asyncio
async def test_load_from_nonexistent_file_raises(tmp_path):
    store = RanksStore()
    missing = tmp_path / "does_not_exist.json"
    with pytest.raises(FileNotFoundError):
        await store.load_from_file(missing)


@pytest.mark.asyncio
async def test_get_rank_by_points_boundaries(tmp_path):
    data = [
        {"min_points": 0, "max_points": 9, "name": "A", "cashback_percent": 1},
        {"min_points": 10, "max_points": 19, "name": "B", "cashback_percent": 2},
    ]
    p = tmp_path / "ranks2.json"
    p.write_text(json.dumps(data))

    store = RanksStore()
    await store.load_from_file(p)

    r = await store.get_rank_by_points(0)
    assert r is not None and r.name == "A"

    r = await store.get_rank_by_points(9)
    assert r is not None and r.name == "A"

    r = await store.get_rank_by_points(10)
    assert r is not None and r.name == "B"

    r = await store.get_rank_by_points(1000)
    assert r is not None and r.name == "B"


@pytest.mark.parametrize(
    "data",
    [
        [],
        [{"min": 0, "max": 0, "title": "A", "cashback": 101}],
        [
            {"min": 0, "max": 8, "title": "A", "cashback": 0},
            {"min": 10, "max": 0, "title": "B", "cashback": 3},
        ],
    ],
)
async def test_invalid_reload_keeps_ranks(tmp_path, ranks, data):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        await ranks.load_from_file(p)
    assert (await ranks.get_rank_by_points(100)).cashback_percent == 3
    assert (await ranks.get_rank_by_points(-1)) is None
