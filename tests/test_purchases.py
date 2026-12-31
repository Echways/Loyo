import asyncio
from secrets import randbelow

import pytest
from sqlalchemy import select

from loyo.services.purchases import confirm, create
from loyo.storage.models.purchase import Pending, PurchaseHistory
from loyo.storage.models.user import User

pytestmark = pytest.mark.asyncio

AMOUNT = 1_000
BALANCE = 1_500
PRODUCT = {"id": "test-product", "title": "Test product", "price": AMOUNT}
FIELDS = tuple(column.key for column in PurchaseHistory.__table__.columns)


def _user_id():
    return (1 << 52) + randbelow(1 << 52)


def _snapshot(row):
    return None if row is None else {field: getattr(row, field) for field in FIELDS}


async def _balances(session, user_id):
    result = await session.execute(
        select(User.bonus_points, User.rank_points).where(User.tg_id == user_id)
    )
    return tuple(result.one())


async def _create_funded(session, user_id, count):
    session.add(User(tg_id=user_id, bonus_points=BALANCE, rank_points=0))
    await session.flush()

    purchases = []
    for _ in range(count):
        purchase = await create(session, user_id, dict(PRODUCT), AMOUNT)
        assert isinstance(purchase, Pending)
        assert purchase.user_id == user_id
        purchases.append(_snapshot(purchase))
    return purchases


async def _assert_confirmed(session, original, confirmed, admin_id):
    purchase_id = original["purchase_id"]
    pending = await session.get(Pending, purchase_id)
    history = await session.get(PurchaseHistory, purchase_id)

    assert pending is not None
    assert history is not None
    assert _snapshot(pending) == _snapshot(history) == confirmed
    for field in (
        "purchase_id",
        "user_id",
        "product_id",
        "product_title",
        "price",
        "created_at",
    ):
        assert confirmed[field] == original[field]
    assert confirmed["status"] == "confirmed"
    assert confirmed["confirmed_by"] == admin_id
    assert confirmed["confirmed_at"] is not None


async def _race(sessions, ranks, user_id, attempts, *, allow_insufficient=False):
    ready = [asyncio.Event(), asyncio.Event()]

    async def attempt(index, purchase_id, admin_id):
        rejected = False
        try:
            async with sessions.begin() as s:
                await s.execute(select(1))
                ready[index].set()
                await ready[1 - index].wait()
                try:
                    result = await confirm(s, ranks, purchase_id, admin_id)
                except ValueError:
                    rejected = True
                    raise
                if result is None:
                    return ("duplicate", purchase_id, admin_id, None, None)
                assert isinstance(result, Pending)
                return (
                    "confirmed",
                    purchase_id,
                    admin_id,
                    _snapshot(result),
                    await _balances(s, user_id),
                )
        except ValueError:
            if not (allow_insufficient and rejected):
                raise
            return ("insufficient", purchase_id, admin_id, None, None)

    tasks = [
        asyncio.create_task(attempt(index, purchase_id, admin_id))
        for index, (purchase_id, admin_id) in enumerate(attempts)
    ]
    try:
        return await asyncio.wait_for(asyncio.gather(*tasks), timeout=15)
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def test_concurrent_duplicate_confirms_apply_once(sessions, ranks):
    user_id = _user_id()
    async with sessions.begin() as s:
        (original,) = await _create_funded(s, user_id, 1)
    purchase_id = original["purchase_id"]

    outcomes = await _race(
        sessions, ranks, user_id, [(purchase_id, 101), (purchase_id, 102)]
    )

    assert sorted(outcome[0] for outcome in outcomes) == ["confirmed", "duplicate"]
    _, _, admin_id, confirmed, winning_balances = next(
        outcome for outcome in outcomes if outcome[0] == "confirmed"
    )
    async with sessions.begin() as s:
        await _assert_confirmed(s, original, confirmed, admin_id)
        assert await _balances(s, user_id) == winning_balances == (500, 1)


async def test_competing_confirms_cannot_spend_the_same_balance(sessions, ranks):
    user_id = _user_id()
    async with sessions.begin() as s:
        purchases = await _create_funded(s, user_id, 2)
        originals = {purchase["purchase_id"]: purchase for purchase in purchases}
        assert len(originals) == 2
        history_before = {
            purchase_id: _snapshot(await s.get(PurchaseHistory, purchase_id))
            for purchase_id in originals
        }

    async with sessions.begin() as s:
        assert await _balances(s, user_id) == (BALANCE, 0)
        for purchase_id, original in originals.items():
            assert _snapshot(await s.get(Pending, purchase_id)) == original

    outcomes = await _race(
        sessions,
        ranks,
        user_id,
        [
            (purchase_id, admin_id)
            for admin_id, purchase_id in enumerate(originals, 101)
        ],
        allow_insufficient=True,
    )

    assert sorted(outcome[0] for outcome in outcomes) == ["confirmed", "insufficient"]
    _, winner_id, admin_id, confirmed, winning_balances = next(
        outcome for outcome in outcomes if outcome[0] == "confirmed"
    )
    _, loser_id, *_ = next(
        outcome for outcome in outcomes if outcome[0] == "insufficient"
    )
    async with sessions.begin() as s:
        await _assert_confirmed(s, originals[winner_id], confirmed, admin_id)
        assert _snapshot(await s.get(Pending, loser_id)) == originals[loser_id]
        assert (
            _snapshot(await s.get(PurchaseHistory, loser_id))
            == history_before[loser_id]
        )
        assert await _balances(s, user_id) == winning_balances == (500, 1)
        assert 0 <= winning_balances[0] < AMOUNT


async def test_confirm_persists_matching_purchase_history(sessions, ranks):
    user_id = _user_id()
    async with sessions.begin() as s:
        pending = await create(s, user_id, dict(PRODUCT), 0)
        assert isinstance(pending, Pending)
        assert pending.user_id == user_id
        original = _snapshot(pending)
        user = await s.scalar(select(User).where(User.tg_id == user_id))
        assert user is not None
        user.bonus_points = BALANCE

    async with sessions.begin() as s:
        result = await confirm(s, ranks, original["purchase_id"], 101)
        assert isinstance(result, Pending)
        confirmed = _snapshot(result)

    async with sessions.begin() as s:
        await _assert_confirmed(s, original, confirmed, 101)


async def test_rollback_after_confirm_restores_purchase_history_and_balances(
    sessions, ranks
):
    class RollBack(Exception):
        pass

    user_id = _user_id()
    async with sessions.begin() as s:
        (original,) = await _create_funded(s, user_id, 1)
    purchase_id = original["purchase_id"]

    async with sessions.begin() as s:
        history_before = _snapshot(await s.get(PurchaseHistory, purchase_id))
        balances_before = await _balances(s, user_id)

    with pytest.raises(RollBack):
        async with sessions.begin() as s:
            result = await confirm(s, ranks, purchase_id, 101)
            assert isinstance(result, Pending)
            await s.flush()
            await _assert_confirmed(s, original, _snapshot(result), 101)
            assert await _balances(s, user_id) != balances_before
            raise RollBack

    async with sessions.begin() as s:
        assert _snapshot(await s.get(Pending, purchase_id)) == original
        assert _snapshot(await s.get(PurchaseHistory, purchase_id)) == history_before
        assert await _balances(s, user_id) == balances_before
        result = await confirm(s, ranks, purchase_id, 102)
        assert isinstance(result, Pending)
        confirmed = _snapshot(result)

    async with sessions.begin() as s:
        await _assert_confirmed(s, original, confirmed, 102)
