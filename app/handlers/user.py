from html import escape

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.keyboards.catalog import catalog_markup
from app.keyboards.inline import ProfileCB, profile_markup
from app.keyboards.reply import index_reply_kb
from app.repos.purchase import history, waiting
from app.repos.user import account
from app.views import card, money, profile


def user_router(sessions, catalog, ranks):
    router = Router()

    async def load(tg):
        async with sessions.begin() as session:
            return await account(session, tg.id, register=True, username=tg.username)

    @router.message(Command("start", "cancel"))
    async def start(message: Message, state: FSMContext):
        await state.clear()
        await load(message.from_user)
        await message.answer_rich(
            card(
                "Loyo",
                "Выберите товар и покажите номер заявки на кассе.",
                "В профиле доступны бонусы, ранг и история покупок. Заявки в ожидании · /orders",
            ),
            reply_markup=index_reply_kb,
        )

    @router.message(Command("orders"))
    async def orders(message: Message, state: FSMContext):
        await state.clear()
        async with sessions() as session:
            rows = await waiting(session, message.from_user.id)
        items = [
            f"<b>{escape(row.product_title or 'Товар')}</b> · {money(row.price or 0)} · <code>{escape(row.purchase_id)}</code>"
            for row in rows
        ]
        await message.answer_rich(
            card("Заявки в ожидании", *(items or ["Нет заявок в ожидании."]))
        )

    @router.message(Command("profile"))
    @router.message(F.text == "👤 Мой профиль")
    async def show_profile(message: Message, state: FSMContext):
        await state.clear()
        user = await load(message.from_user)
        rank = await ranks.get_rank_by_points(user.rank_points)
        await message.answer_rich(profile(user, rank), reply_markup=profile_markup())

    @router.message(Command("catalog"))
    @router.message(F.text == "👀 Список товаров")
    async def show_catalog(message: Message, state: FSMContext):
        await state.clear()
        root = catalog.root
        await message.answer_rich(
            card(
                root["title"],
                "Выберите категорию или товар."
                if root["items"]
                else "Товаров пока нет.",
            ),
            reply_markup=catalog_markup(root),
        )

    @router.callback_query(ProfileCB.filter())
    async def details(query: CallbackQuery, callback_data: ProfileCB):
        action = callback_data.action
        user = await load(query.from_user)
        rank = await ranks.get_rank_by_points(user.rank_points)
        if action == "profile":
            view = profile(user, rank)
        elif action == "rank_progress":
            upcoming = next(
                (r for r in await ranks.all_ranks() if r.min_points > user.rank_points),
                None,
            )
            view = card(
                rank.name,
                f"Очки ранга · <b>{user.rank_points}</b>",
                f"До ранга «{escape(upcoming.name)}» осталось <b>{upcoming.min_points - user.rank_points}</b>. Кешбэк на этом ранге · {upcoming.cashback_percent}%."
                if upcoming
                else "У вас максимальный ранг.",
            )
        elif action == "purchase_history":
            async with sessions() as session:
                rows = await history(session, user.tg_id)
            items = [
                f"<b>{escape(row.product_title or 'Товар')}</b> · {money(row.price or 0)} · +{row.awarded_points or 0} бонусов"
                + (f" · {row.confirmed_at:%d.%m.%Y}" if row.confirmed_at else "")
                for row in rows
            ]
            view = card(
                "Последние покупки",
                *(items or ["Здесь появятся подтверждённые покупки."]),
            )
        elif action == "help":
            view = card(
                "Как работают бонусы",
                "1 бонус = 1 ₽. Выберите сумму списания до оплаты.",
                "Кешбэк начисляется после подтверждения покупки без списания бонусов.",
                "За каждые 100 ₽ оплаты вы получаете 1 очко ранга. Минимум за покупку — 1 очко.",
            )
        else:
            await query.answer("Откройте профиль заново.")
            return
        await query.message.edit_text(
            rich_message=view, reply_markup=profile_markup(action != "profile")
        )
        await query.answer()

    return router
