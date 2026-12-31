import asyncio
from decimal import InvalidOperation
from html import escape

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from nalogo.exceptions import DomainException
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from loyo.services.receipts import ReceiptError
from loyo.telegram.views import card, money


def receipt_actions(order, receipts):
    if not receipts.enabled or not order.price or len(order.purchase_id.encode()) > 50:
        return None
    kb = InlineKeyboardBuilder()
    kb.button(
        text="Онлайн · Готовый чек", callback_data="tax:link:" + order.purchase_id
    )
    if order.product_id in receipts.products:
        kb.button(
            text="Наличные · Новый чек", callback_data="tax:cash:" + order.purchase_id
        )
    return kb.adjust(1).as_markup()


def receipt_router(admins, receipts):
    router = Router()

    async def deliver(message, admin, ref, **options):
        try:
            async with asyncio.timeout(35):
                order, url = await receipts.process(ref, admin, **options)
        except ReceiptError as exc:
            view = card("Чек не отправлен", escape(str(exc)))
        except IntegrityError:
            view = card("Проверьте привязку", "Чек или покупка уже заняты.")
        except (
            TimeoutError,
            DomainException,
            SQLAlchemyError,
            ValueError,
            TypeError,
            InvalidOperation,
            AttributeError,
        ):
            view = card(
                "Статус чека неизвестен",
                "Сверьте покупку в «Моём налоге» до любых действий.",
            )
        else:
            kb = InlineKeyboardBuilder()
            kb.button(text="Открыть чек", url=url)
            try:
                await message.bot.send_rich_message(
                    chat_id=order.user_id,
                    rich_message=card(
                        "Чек · Мой налог",
                        f"{escape(order.product_title)} · {money(order.price)}",
                    ),
                    reply_markup=kb.as_markup(),
                )
            except TelegramAPIError:
                view = card(
                    "Чек сохранён",
                    f"Повторить отправку · <code>/receipt {escape(ref)}</code>",
                )
            else:
                view = card("Чек отправлен", escape(order.product_title))
        await message.answer_rich(view)

    @router.message(Command("receipt"))
    async def attach(message: Message, command: CommandObject):
        if message.from_user.id not in admins or not receipts.enabled:
            await message.answer_rich(card("Доступ запрещён"))
            return
        args = (command.args or "").split()
        if len(args) not in (1, 2):
            await message.answer_rich(
                card("Готовый чек", "<code>/receipt номер_заявки ID_чека</code>")
            )
            return
        await deliver(
            message,
            message.from_user.id,
            args[0],
            existing=args[1] if len(args) == 2 else None,
        )

    @router.callback_query(F.data.startswith("tax:"))
    async def action(query: CallbackQuery):
        if query.from_user.id not in admins or not receipts.enabled:
            await query.answer("Доступ запрещён.", show_alert=True)
            return
        choice, _, ref = query.data.removeprefix("tax:").partition(":")
        try:
            order = await receipts.order(ref)
        except ReceiptError as exc:
            await query.answer(str(exc), show_alert=True)
            return
        await query.answer()
        if choice == "issue":
            await deliver(query.message, query.from_user.id, ref, issue=True)
        elif choice == "link":
            await query.message.answer_rich(
                card(
                    "Готовый чек",
                    "Сверьте покупателя и время. Вставьте ID чека вместо ID.",
                    f"<code>/receipt {escape(ref)} ID</code>",
                )
            )
        elif choice == "cash" and order.product_id in receipts.products:
            kb = InlineKeyboardBuilder()
            kb.button(text="Зарегистрировать доход", callback_data="tax:issue:" + ref)
            kb.button(text="Отмена", callback_data="tax:cancel:" + ref)
            await query.message.answer_rich(
                card(
                    "Наличные · Физлицо",
                    f"{escape(order.product_title)} · {money(order.price)}",
                    f"Заявка · <code>{escape(ref)}</code>",
                    "Проверьте, что чек ещё не выпущен. Доход будет передан в ФНС.",
                ),
                reply_markup=kb.adjust(1).as_markup(),
            )
        elif choice == "cancel":
            await query.message.edit_text(rich_message=card("Окно закрыто"))

    return router
