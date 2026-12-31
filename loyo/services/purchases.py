from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from loyo.services.ranks import RanksStore
from loyo.storage.models.purchase import Pending, PurchaseHistory
from loyo.storage.repos.user import account


def now():
    return datetime.now(UTC).replace(tzinfo=None)


async def create(
    session: AsyncSession,
    user_id: int,
    product: dict,
    amount: int,
    *,
    purchase_id: str | None = None,
) -> Pending:
    price = product["price"]
    if (
        type(price) is not int
        or price <= 0
        or type(amount) is not int
        or not 0 <= amount <= price
    ):
        raise ValueError("Проверьте цену и сумму списания.")
    user = await account(session, user_id, register=True, lock=True)
    if amount > user.bonus_points:
        raise ValueError(f"Доступно бонусов: {user.bonus_points}.")
    if purchase_id and await session.get(Pending, purchase_id):
        raise ValueError("Заявка уже создана. Для новой покупки откройте каталог.")
    fields = {
        "purchase_id": purchase_id or uuid4().hex,
        "user_id": user_id,
        "product_id": product["id"],
        "product_title": product["title"],
        "price": price - amount,
        "status": "waiting",
        "created_at": now(),
        "payload": product,
    }
    pending = Pending(**fields)
    session.add_all([pending, PurchaseHistory(**fields)])
    await session.flush()
    return pending


async def confirm(
    session: AsyncSession, ranks: RanksStore, purchase_id: str, admin_id: int
) -> Pending | None:
    order = await session.get(
        Pending, purchase_id, with_for_update=True, populate_existing=True
    )
    if not order or order.status != "waiting":
        return None
    record = await session.get(PurchaseHistory, purchase_id, with_for_update=True)
    if (
        not record
        or record.status != "waiting"
        or record.user_id != order.user_id
        or record.price != order.price
        or record.product_id != order.product_id
        or record.payload != order.payload
    ):
        raise ValueError("Проверьте историю заявки.")
    original = order.payload.get("price") if isinstance(order.payload, dict) else None
    paid = order.price
    if (
        type(original) is not int
        or original <= 0
        or paid is None
        or not 0 <= paid <= original
    ):
        raise ValueError("Некорректная цена в заявке.")
    spent = original - paid
    user = await account(session, order.user_id, lock=True)
    if spent > user.bonus_points:
        raise ValueError("У покупателя недостаточно бонусов. Оформите новую заявку.")
    rank = await ranks.get_rank_by_points(user.rank_points)
    percent = rank.cashback_percent
    reward = max(1, paid * percent // 100) if not spent and percent else 0
    user.bonus_points += reward - spent
    user.rank_points += max(1, paid // 100)
    confirmed_at = now()
    for row in (order, record):
        row.status = "confirmed"
        row.confirmed_by = admin_id
        row.confirmed_at = confirmed_at
        row.awarded_points = reward
    await session.flush()
    return order
