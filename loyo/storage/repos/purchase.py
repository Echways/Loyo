from sqlalchemy import select

from loyo.storage.models.purchase import Pending, PurchaseHistory


async def history(session, user_id: int):
    rows = await session.scalars(
        select(PurchaseHistory)
        .where(
            PurchaseHistory.user_id == user_id, PurchaseHistory.status == "confirmed"
        )
        .order_by(PurchaseHistory.confirmed_at.desc(), PurchaseHistory.purchase_id)
        .limit(10)
    )
    return rows.all()


async def waiting(session, user_id: int):
    rows = await session.scalars(
        select(Pending)
        .where(Pending.user_id == user_id, Pending.status == "waiting")
        .order_by(Pending.created_at.desc(), Pending.purchase_id)
        .limit(10)
    )
    return rows.all()
