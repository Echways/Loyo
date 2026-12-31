import logging

from aiogram import F, Router
from aiogram.types import ErrorEvent, Message

from loyo.telegram.views import card

from .admin import admin_router
from .catalog import catalog_router
from .receipts import receipt_router
from .user import user_router


def router(sessions, admins, catalog, ranks, ranks_file, redis, receipts):
    root = Router()
    root.message.filter(F.chat.type == "private", F.from_user.id == F.chat.id)
    root.callback_query.filter(
        lambda query: isinstance(query.message, Message),
        F.message.chat.type == "private",
        F.from_user.id == F.message.chat.id,
    )

    @root.error()
    async def failure(event: ErrorEvent):
        logging.getLogger(__name__).error(
            "Update %s failed (%s)",
            event.update.update_id,
            type(event.exception).__name__,
        )
        if query := event.update.callback_query:
            await query.answer(
                "Ошибка. Проверьте заявки через /orders перед повтором.",
                show_alert=True,
            )
        elif (message := event.update.message) and message.chat.type == "private":
            await message.answer_rich(
                card("Ошибка", "Проверьте /orders и /profile перед повтором.")
            )

    root.include_routers(
        admin_router(sessions, admins, catalog, ranks, ranks_file, redis, receipts),
        receipt_router(admins, receipts),
        user_router(sessions, catalog, ranks),
        catalog_router(sessions, admins, catalog),
    )
    return root
