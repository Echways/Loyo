import logging
from uuid import uuid4

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.keyboards.catalog import (
    CatalogCB,
    RedeemCB,
    catalog_markup,
    confirm_markup,
    redeem_markup,
)
from app.repos.user import account
from app.services.purchases import create
from app.views import card, product_view, receipt


def catalog_router(sessions, admins, catalog):
    router = Router()

    @router.callback_query(CatalogCB.filter(F.action.in_({"open", "product"})))
    async def browse(query: CallbackQuery, callback_data: CatalogCB, state: FSMContext):
        item = catalog.nodes.get(callback_data.node_id)
        if not item or (item["type"] == "category") != (callback_data.action == "open"):
            await query.answer("Каталог изменился. Откройте /catalog.", show_alert=True)
            return
        await state.clear()
        if item["type"] == "category":
            view = card(
                item["title"],
                "Выберите товар." if item["items"] else "Здесь пока нет товаров.",
            )
            markup = catalog_markup(item)
        else:
            async with sessions.begin() as s:
                user = await account(s, query.from_user.id, register=True)
            token = uuid4().hex
            await state.set_data(
                {"token": token, "item": item, "balance": user.bonus_points}
            )
            view = product_view(item, user.bonus_points)
            markup = redeem_markup(token)
        await query.message.edit_text(rich_message=view, reply_markup=markup)
        await query.answer()

    async def submit(event, state, data, amount):
        item = data["item"]
        if item != catalog.nodes.get(item["id"]):
            await state.clear()
            return card("Товар изменился", "Проверьте цену в /catalog.")
        if not admins:
            await state.clear()
            return card("Приём заявок приостановлен", "Обратитесь на кассу.")
        try:
            async with sessions.begin() as s:
                order = await create(
                    s, event.from_user.id, item, amount, purchase_id=data["token"]
                )
        except ValueError as exc:
            return card(
                "Заявка не оформлена",
                str(exc),
                "Выберите сумму заново или откройте /catalog.",
            )
        await state.clear()
        delivered = False
        for admin in admins:
            try:
                await event.bot.send_rich_message(
                    chat_id=admin,
                    rich_message=receipt(order, "Проверка оплаты"),
                    reply_markup=confirm_markup(order.purchase_id),
                )
                delivered = True
            except TelegramAPIError:
                logging.getLogger(__name__).warning(
                    "Could not deliver purchase request"
                )
        return card(
            "Заявка создана",
            f"Номер · <code>{order.purchase_id}</code>",
            f"К оплате · <b>{order.price} ₽</b>",
            "Покажите номер на кассе. Бонусы спишутся при подтверждении."
            if delivered
            else "Уведомление не доставлено. Попросите кассира проверить номер через /pending.",
        )

    @router.callback_query(RedeemCB.filter())
    async def redeem(query: CallbackQuery, callback_data: RedeemCB, state: FSMContext):
        data = await state.get_data()
        if callback_data.token != data.get("token"):
            await query.answer("Карточка устарела. Откройте /catalog.", show_alert=True)
            return
        choice = callback_data.choice
        if data.get("custom") and choice != "cancel":
            await query.answer("Введите сумму или отмените покупку.", show_alert=True)
            return
        item = data["item"]
        limit = min(data["balance"], item["price"])
        markup = None
        if choice == "cancel":
            await state.clear()
            view = card("Покупка отменена", "Вернуться к товарам · /catalog")
        elif choice == "custom":
            await state.update_data(custom=True)
            view = card(
                item["title"],
                f"Отправьте целое число от 0 до <b>{limit}</b>.",
                "Для отмены нажмите кнопку ниже.",
            )
            markup = redeem_markup(data["token"], custom=True)
        elif choice in {"all", "none"}:
            view = await submit(query, state, data, limit if choice == "all" else 0)
        else:
            await query.answer("Неизвестное действие.")
            return
        await query.message.edit_text(rich_message=view, reply_markup=markup)
        await query.answer()

    @router.message()
    async def custom(message: Message, state: FSMContext):
        data = await state.get_data()
        if not data.get("custom"):
            await message.answer_rich(card("Меню", "Откройте /catalog или /profile."))
            return
        text = (message.text or "").strip()
        limit = min(data["balance"], data["item"]["price"])
        if (
            not text.isascii()
            or not text.isdecimal()
            or len(text) > 10
            or int(text) > limit
        ):
            await message.answer_rich(
                card(
                    "Проверьте сумму",
                    f"Введите целое число от 0 до {limit} или отправьте /cancel.",
                )
            )
            return
        await message.answer_rich(await submit(message, state, data, int(text)))

    @router.callback_query()
    async def outdated(query: CallbackQuery):
        await query.answer("Откройте меню заново через /start.")

    return router
