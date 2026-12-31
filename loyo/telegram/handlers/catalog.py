import logging
from html import escape
from uuid import uuid4

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from loyo.services.purchases import create
from loyo.storage.repos.user import account
from loyo.telegram.keyboards.catalog import (
    CatalogCB,
    RedeemCB,
    catalog_markup,
    checkout_markup,
    confirm_markup,
    number_markup,
    redeem_markup,
)
from loyo.telegram.keyboards.reply import index_reply_kb
from loyo.telegram.views import card, checkout_view, money, product_view, receipt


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
            markup = redeem_markup(token, min(user.bonus_points, item["price"]))
        await query.message.edit_text(rich_message=view, reply_markup=markup)
        await query.answer()

    async def submit(event, state, data, amount):
        item = data["item"]
        if item != catalog.nodes.get(item["id"]):
            await state.clear()
            return card("Товар изменился", "Проверьте цену в /catalog."), None
        if not admins:
            await state.clear()
            return card("Приём заявок приостановлен", "Обратитесь на кассу."), None
        try:
            async with sessions.begin() as s:
                order = await create(
                    s, event.from_user.id, item, amount, purchase_id=data["token"]
                )
        except ValueError as exc:
            await state.clear()
            return card(
                "Заявка не оформлена",
                str(exc),
                "Проверьте /orders. Новый выбор · /catalog",
            ), None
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
            f"{escape(order.product_title)} · <b>{money(order.price)}</b>",
            f"Номер · <code>{order.purchase_id}</code>",
            "Покажите номер на кассе."
            if delivered
            else "Уведомление не доставлено. Попросите кассира проверить номер через /pending.",
        ), number_markup(order.purchase_id)

    async def preview(state, data, amount):
        token = uuid4().hex
        await state.set_data(
            {**data, "custom": False, "amount": amount, "token": token}
        )
        return checkout_view(data["item"], amount), checkout_markup(
            token, review=True, can_redeem=bool(data["balance"])
        )

    @router.callback_query(RedeemCB.filter())
    async def redeem(query: CallbackQuery, callback_data: RedeemCB, state: FSMContext):
        data = await state.get_data()
        if callback_data.token != data.get("token"):
            await query.answer(
                "Карточка устарела. Проверьте /orders или откройте /catalog.",
                show_alert=True,
            )
            return
        choice = callback_data.choice
        item = data["item"]
        limit = min(data["balance"], item["price"])
        markup = None
        if choice == "cancel":
            await state.clear()
            view = card("Покупка отменена", "Каталог · /catalog")
        elif choice == "submit" and "amount" in data:
            await query.answer()
            view, markup = await submit(query, state, data, data["amount"])
        elif choice in {"change", "back"}:
            target = item["id"] if choice == "change" else item["parent_id"]
            action = "product" if choice == "change" else "open"
            await browse(query, CatalogCB(action=action, node_id=target), state)
            return
        elif data.get("custom") or "amount" in data:
            await query.answer("Откройте последнюю карточку.", show_alert=True)
            return
        elif choice == "custom" and limit:
            token = uuid4().hex
            await state.update_data(custom=True, token=token)
            view = card(
                item["title"],
                f"Сколько бонусов списать? Введите от 0 до <b>{limit}</b>.",
            )
            markup = checkout_markup(token)
        elif choice == "none" or (choice == "all" and limit):
            view, markup = await preview(state, data, limit if choice == "all" else 0)
        else:
            await query.answer("Откройте /catalog.")
            return
        await query.message.edit_text(rich_message=view, reply_markup=markup)
        if choice != "submit":
            await query.answer()

    @router.message()
    async def custom(message: Message, state: FSMContext):
        data = await state.get_data()
        if not data.get("custom"):
            await message.answer_rich(
                card("Меню", "Выберите раздел."), reply_markup=index_reply_kb
            )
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
                    f"Введите целое число от 0 до {limit}.",
                ),
                reply_markup=checkout_markup(data["token"]),
            )
            return
        view, markup = await preview(state, data, int(text))
        await message.answer_rich(view, reply_markup=markup)

    @router.callback_query()
    async def outdated(query: CallbackQuery):
        await query.answer("Откройте меню заново через /start.")

    return router
