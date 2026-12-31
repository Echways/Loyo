import asyncio
from html import escape

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message
from redis.exceptions import RedisError
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from loyo.services.purchases import confirm
from loyo.storage.models.purchase import Pending
from loyo.storage.models.user import User
from loyo.storage.repos.user import adjust
from loyo.telegram.handlers.receipts import receipt_actions
from loyo.telegram.keyboards.catalog import CatalogCB, confirm_markup
from loyo.telegram.views import card, receipt


async def broadcast(message, sessions, body):
    sent = failed = last_id = 0
    view = card("Новости магазина", escape(body))
    while True:
        async with sessions() as s:
            users = (
                await s.execute(
                    select(User.id, User.tg_id)
                    .where(User.id > last_id)
                    .order_by(User.id)
                    .limit(100)
                )
            ).all()
        if not users:
            break
        last_id = users[-1].id
        for _, uid in users:
            try:
                try:
                    await message.bot.send_rich_message(chat_id=uid, rich_message=view)
                except TelegramRetryAfter as exc:
                    await asyncio.sleep(exc.retry_after)
                    await message.bot.send_rich_message(chat_id=uid, rich_message=view)
                sent += 1
            except TelegramAPIError:
                failed += 1
            await asyncio.sleep(0.05)
    await message.answer_rich(
        card("Рассылка завершена", f"Отправлено · {sent}", f"Ошибок · {failed}")
    )


def admin_router(sessions, admins, catalog, ranks, ranks_file, redis, receipts):
    router = Router()
    job = None

    @router.shutdown()
    async def stop():
        if job and not job.done():
            job.cancel()
            await asyncio.gather(job, return_exceptions=True)

    @router.message(
        Command(
            "commands",
            "reload_ranks",
            "reload_catalog",
            "health",
            "broadcast",
            "add_bonus_points",
            "add_rank_points",
            "pending",
        )
    )
    async def admin(message: Message, command: CommandObject):
        nonlocal job
        if message.from_user.id not in admins:
            await message.answer_rich(
                card("Доступ запрещён", "Команда доступна администратору.")
            )
            return
        cmd = command.command
        args = (command.args or "").strip()
        if cmd == "commands":
            view = card(
                "Управление",
                "/health · состояние сервисов",
                "/pending номер · найти заявку",
                "/receipt номер ID · отправить чек" if receipts.enabled else "",
                "/reload_ranks · обновить ранги",
                "/reload_catalog · обновить каталог",
                "/add_bonus_points ID сумма · бонусы",
                "/add_rank_points ID сумма · очки ранга",
                "/broadcast текст · рассылка",
            )
        elif cmd == "health":
            try:
                async with sessions() as s:
                    await s.execute(text("SELECT 1"))
                db = "работает"
            except (SQLAlchemyError, OSError):
                db = "недоступна"
            try:
                cache = "работает" if await redis.ping() else "недоступен"
            except RedisError:
                cache = "недоступен"
            view = card("Состояние сервисов", f"База данных · {db}", f"Redis · {cache}")
        elif cmd in {"reload_ranks", "reload_catalog"}:
            try:
                if cmd == "reload_ranks":
                    await ranks.load_from_file(ranks_file)
                else:
                    await catalog.reload()
                view = card("Данные обновлены")
            except (OSError, ValueError, TypeError):
                view = card("Проверьте файл", "Сохранена предыдущая версия.")
        elif cmd == "pending":
            async with sessions() as s:
                order = await s.get(Pending, args)
            if order and order.status == "waiting":
                await message.answer_rich(
                    receipt(order, "Проверка оплаты"), reply_markup=confirm_markup(args)
                )
                return
            view = card(
                "Активная заявка не найдена", "Проверьте номер и статус оплаты."
            )
        elif cmd == "broadcast":
            if not args:
                view = card("Укажите текст", "<code>/broadcast Текст сообщения</code>")
            elif job and not job.done():
                view = card("Рассылка уже выполняется")
            else:
                job = asyncio.create_task(broadcast(message, sessions, args))
                view = card("Рассылка началась")
        else:
            try:
                uid, delta = map(int, args.split())
                if not 0 < uid < 2**52 or not delta:
                    raise ValueError
            except ValueError:
                view = card("Проверьте аргументы", f"<code>/{cmd} 123 10</code>")
            else:
                try:
                    rank = cmd == "add_rank_points"
                    async with sessions.begin() as s:
                        total = await adjust(
                            s,
                            uid,
                            delta,
                            rank=rank,
                            bot_id=message.bot.id,
                            admin_id=message.from_user.id,
                            message_id=message.message_id,
                        )
                    view = card(
                        "Очки ранга" if rank else "Бонусы",
                        f"ID · <code>{uid}</code>",
                        f"Новый баланс · <b>{total}</b>",
                    )
                except ValueError as exc:
                    view = card("Операция отклонена", escape(str(exc)))
        await message.answer_rich(view)

    @router.callback_query(CatalogCB.filter(F.action == "admin_confirm"))
    async def approve(query: CallbackQuery, callback_data: CatalogCB):
        if query.from_user.id not in admins:
            await query.answer("Доступ запрещён.", show_alert=True)
            return
        try:
            async with sessions.begin() as s:
                order = await confirm(
                    s, ranks, callback_data.purchase_id, query.from_user.id
                )
        except ValueError as exc:
            await query.answer(str(exc), show_alert=True)
            return
        if not order:
            await query.answer("Заявка не найдена или уже обработана.", show_alert=True)
            return
        view = receipt(order, "Оплата подтверждена")
        try:
            await query.bot.send_rich_message(chat_id=order.user_id, rich_message=view)
            status = "Покупатель уведомлён."
        except TelegramAPIError:
            status = "Оплата подтверждена. Не удалось уведомить покупателя."
        await query.answer(status)
        await query.message.edit_text(
            rich_message=view, reply_markup=receipt_actions(order, receipts)
        )

    return router
