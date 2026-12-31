from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


async def account(
    session: AsyncSession, user_id: int, *, register=False, lock=False, username=None
) -> User:
    if register:
        await session.execute(
            insert(User)
            .values(tg_id=user_id, username=username)
            .on_conflict_do_nothing(index_elements=[User.tg_id])
        )
    query = select(User).where(User.tg_id == user_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    user = await session.scalar(query)
    if user is None:
        raise ValueError("Аккаунт не найден.")
    return user


async def adjust(session, user_id: int, delta: int, *, rank: bool) -> int:
    user = await account(session, user_id, lock=True)
    total = (user.rank_points if rank else user.bonus_points) + delta
    if not 0 <= total <= 2_147_483_647:
        raise ValueError("Итоговый баланс вне допустимого диапазона.")
    if rank:
        user.rank_points = total
    else:
        user.bonus_points = total
    return total
