from sqlalchemy import select

from app.models.purchase import PurchaseHistory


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
