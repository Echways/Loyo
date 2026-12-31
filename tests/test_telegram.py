import json
import os
from datetime import UTC, datetime
from secrets import randbelow
from unittest.mock import AsyncMock

import httpx
import pytest
from aiogram.methods import AnswerCallbackQuery, EditMessageText, SendRichMessage
from aiogram.types import CallbackQuery, Chat, Message, Update, User

from loyo.config import Settings
from loyo.factory import create_app
from loyo.telegram.keyboards.catalog import CatalogCB
from loyo.telegram.views import card


def test_settings_and_escaping():
    cfg = Settings(
        _env_file=None, ADMINS="12, 12 23", BOT_TOKEN="secret", DB_DSN="private"
    )
    assert cfg.admin_ids() == (12, 23)
    assert "secret" not in repr(cfg) and "private" not in repr(cfg)
    cfg.ADMINS = "12,broken"
    with pytest.raises(ValueError):
        cfg.admin_ids()
    assert card("<b>&").html == "<h2>&lt;b&gt;&amp;</h2>"


@pytest.fixture
async def chat(request):
    if not os.getenv("TEST_DATABASE_URL") or not os.getenv("TEST_REDIS_URL"):
        pytest.skip("Set TEST_DATABASE_URL and TEST_REDIS_URL")
    customer = randbelow(10**12) + 1000
    admin = customer + 1
    enabled = getattr(request, "param", None) == "tax"
    settings = Settings(
        NALOGO_INN="123456789012" if enabled else "",
        NALOGO_PASSWORD="demo" if enabled else "",
        NALOGO_CASH_PRODUCTS="p_iphone_17" if enabled else "",
        _env_file=None,
        BOT_TOKEN="999000:test",
        DB_DSN=os.environ["TEST_DATABASE_URL"],
        REDIS_DSN=os.environ["TEST_REDIS_URL"],
        ADMINS="" if getattr(request, "param", None) == "disabled" else str(admin),
    )
    async with create_app(settings) as (bot, dp):
        mock = AsyncMock()
        bot.session.make_request = mock

        async def send(
            value, *, uid=customer, callback=False, group=False, message_id=7
        ):
            user = User(id=uid, first_name="Demo", is_bot=False)
            message = Message(
                message_id=message_id,
                date=datetime.now(UTC),
                chat=Chat(
                    id=uid if not group else -10, type="group" if group else "private"
                ),
                from_user=user,
                text=value,
            )
            event = Update(update_id=1, message=message)
            if callback:
                event = Update(
                    update_id=2,
                    callback_query=CallbackQuery(
                        id="cb",
                        from_user=user,
                        chat_instance="test",
                        message=message,
                        data=value,
                    ),
                )
            mock.reset_mock()
            await dp.feed_update(bot, event)
            methods = [call.args[1] for call in mock.await_args_list]
            for method in methods:
                if isinstance(method, AnswerCallbackQuery):
                    continue
                assert isinstance(method, (SendRichMessage, EditMessageText))
                assert method.rich_message.html.startswith("<h2>")
                assert "Ошибка</h2>" not in method.rich_message.html
            return methods

        yield send, customer, admin


def button(method, row=0, column=0):
    return method.reply_markup.inline_keyboard[row][column].callback_data


async def product(send):
    (root,) = await send("/catalog")
    category, _ = await send(button(root), callback=True)
    view, _ = await send(button(category), callback=True)
    return view


async def submit(send, view, column=0):
    review, _ = await send(button(view, 0, column), callback=True)
    assert "Проверьте заявку" in review.rich_message.html
    ack, *result = await send(button(review), callback=True)
    assert isinstance(ack, AnswerCallbackQuery)
    return result


async def test_checkout(chat):
    send, uid, admin = chat
    await send("/start")
    await send(f"/add_bonus_points {uid} 100", uid=admin)
    (profile,) = await send("/profile")
    assert "<b>100</b>" in profile.rich_message.html
    view = await product(send)
    _prompt, _ = await send(button(view, 1), callback=True)
    for invalid in ("-1", "abc", "101", "9" * 100):
        (reply,) = await send(invalid)
        assert "Проверьте сумму" in reply.rich_message.html
    (review,) = await send("75")
    assert "79 925 ₽" in review.rich_message.html
    _, request, summary = await send(button(review), callback=True)
    (stale,) = await send(button(review), callback=True)
    assert "устарела" in stale.text
    assert (
        summary.reply_markup.inline_keyboard[0][0].copy_text.text
        == CatalogCB.unpack(button(request)).purchase_id
    )
    assert request.chat_id == admin
    assert "Заявка создана" in summary.rich_message.html
    receipt, _, edited = await send(button(request), uid=admin, callback=True)
    assert receipt.chat_id == uid and "Списано · 75" in edited.rich_message.html
    (duplicate,) = await send(button(request), uid=admin, callback=True)
    assert "уже обработана" in duplicate.text
    (profile,) = await send("/profile")
    assert "<b>25</b>" in profile.rich_message.html
    history, _ = await send(button(profile, 0, 1), callback=True)
    assert "iPhone" in history.rich_message.html


async def test_access_and_cancel(chat):
    send, _uid, admin = chat
    await send("/start")
    await send(f"/add_bonus_points {_uid} 100", uid=admin)
    assert await send("/profile", group=True) == []
    for name in (
        "commands",
        "health",
        "broadcast",
        "reload_catalog",
        "reload_ranks",
        "add_rank_points",
        "add_bonus_points",
        "pending",
    ):
        (reply,) = await send("/" + name)
        assert "Доступ запрещён" in reply.rich_message.html
    (denied,) = await send(
        CatalogCB(action="admin_confirm", purchase_id="test").pack(), callback=True
    )
    assert "Доступ запрещён" in denied.text
    (health,) = await send("/health", uid=admin)
    assert health.rich_message.html.count("работает") == 2
    view = await product(send)
    prompt, _ = await send(button(view, 1), callback=True)
    cancelled, _ = await send(button(prompt, 1), callback=True)
    assert "отменена" in cancelled.rich_message.html
    (stale,) = await send(button(view), callback=True)
    assert "устарела" in stale.text
    (menu,) = await send("0")
    assert "Меню" in menu.rich_message.html


async def test_no_redemption(chat):
    send, _uid, admin = chat
    view = await product(send)
    order, _summary = await submit(send, view)
    ref = CatalogCB.unpack(button(order)).purchase_id
    (recovered,) = await send("/pending " + ref, uid=admin)
    assert button(recovered) == button(order)
    receipt, _, _ = await send(button(order), callback=True, uid=admin)
    assert "<b>800</b>" in receipt.rich_message.html


async def test_replayed_admin_message_credits_once(chat):
    send, uid, admin = chat
    await send("/start")
    for _ in range(2):
        await send(f"/add_bonus_points {uid} 200", uid=admin)
    (profile,) = await send("/profile")
    assert "<b>200</b>" in profile.rich_message.html


async def test_old_choice_cannot_submit_after_custom_prompt(chat):
    send, uid, admin = chat
    await send("/start")
    await send(f"/add_bonus_points {uid} 20", uid=admin)
    view = await product(send)
    await send(button(view, 1), callback=True)
    response = await send(button(view), callback=True)
    assert len(response) == 1 and isinstance(response[0], AnswerCallbackQuery)


async def test_recover_customer_request(chat):
    send, _, _ = chat
    view = await product(send)
    order, _ = await submit(send, view)
    ref = CatalogCB.unpack(button(order)).purchase_id
    (recovery,) = await send("/orders")
    assert ref in recovery.rich_message.html


@pytest.mark.parametrize("chat", ["disabled"], indirect=True)
async def test_empty_admin_list_disables_all_privileges(chat):
    send, _, admin = chat
    (denied,) = await send("/commands", uid=admin)
    assert "Доступ запрещён" in denied.rich_message.html
    (refused,) = await send(
        CatalogCB(action="admin_confirm", purchase_id="test").pack(),
        uid=admin,
        callback=True,
    )
    assert "Доступ запрещён" in refused.text
    view = await product(send)
    (result,) = await submit(send, view)
    assert "приостановлен" in result.rich_message.html
    (orders,) = await send("/orders")
    assert "Нет заявок" in orders.rich_message.html


async def test_maximum_and_empty_history(chat):
    send, uid, admin = chat
    (profile,) = await send("/profile")
    empty, _ = await send(button(profile, 0, 1), callback=True)
    assert "Здесь появятся" in empty.rich_message.html
    await send(f"/add_bonus_points {uid} 500", uid=admin)
    view = await product(send)
    order, _ = await submit(send, view, 1)
    receipt, _, _ = await send(button(order), callback=True, uid=admin)
    assert "Списано · 500" in receipt.rich_message.html
    (profile,) = await send("/profile")
    assert "Бонусы · <b>0</b>" in profile.rich_message.html
    rank, _ = await send(button(profile), callback=True)
    assert "Золото" in rank.rich_message.html
    (orders,) = await send("/orders")
    assert "Нет заявок" in orders.rich_message.html


async def test_edit_before_submission(chat):
    send, uid, admin = chat
    (home,) = await send("/start")
    for row in home.reply_markup.keyboard:
        for key in row:
            (section,) = await send(key.text)
            assert "Меню" not in section.rich_message.html
    view = await product(send)
    assert len(view.reply_markup.inline_keyboard) == 2
    category, _ = await send(button(view, 1), callback=True)
    assert "Телефоны" in category.rich_message.html
    await send(f"/add_bonus_points {uid} 80000", uid=admin)
    view = await product(send)
    review, _ = await send(button(view, 0, 1), callback=True)
    assert "<b>0 ₽</b>" in review.rich_message.html
    changed, _ = await send(button(review, 1), callback=True)
    (expired,) = await send(button(review), callback=True)
    assert "устарела" in expired.text
    await send(button(changed, 1), callback=True)
    (new,) = await send("0")
    assert "80 000 ₽" in new.rich_message.html
    (orders,) = await send("🧾 Мои заявки")
    assert "Нет заявок" in orders.rich_message.html
    (expired,) = await send(button(new), callback=True)
    assert "устарела" in expired.text


async def test_balance_changes_before_submission(chat):
    send, uid, admin = chat
    await send("/start")
    await send(f"/add_bonus_points {uid} 100", uid=admin)
    view = await product(send)
    review, _ = await send(button(view, 0, 1), callback=True)
    # A separate cashier message must have a distinct message ID.
    await send(f"/add_bonus_points {uid} -50", uid=admin, message_id=8)
    _, failed = await send(button(review), callback=True)
    assert "Доступно бонусов: 50" in failed.rich_message.html
    assert failed.reply_markup is None
    (orders,) = await send("/orders")
    assert "Нет заявок" in orders.rich_message.html


@pytest.mark.parametrize("chat", ["tax"], indirect=True)
async def test_receipt_paths(chat, monkeypatch, sessions):
    import asyncio
    from datetime import timedelta

    from sqlalchemy.exc import IntegrityError

    from loyo.services.purchases import now
    from loyo.services.receipts import ReceiptError, Receipts
    from loyo.storage.models.purchase import TaxReceipt

    send, uid, admin = chat
    cash = f"cash{uid}"
    issued = []
    ref = ""

    async def transport(self, request, **kwargs):
        path = request.url.path
        if path.endswith("/auth/lkfl"):
            data = {"token": "test", "profile": {"inn": "123456789012"}}
        elif path.endswith("/income"):
            async with sessions() as session:
                assert await session.get(TaxReceipt, ref)
            issued.append(json.loads(request.content))
            if len(issued) > 1:
                raise httpx.ReadTimeout("Lost response", request=request)
            data = {"approvedReceiptUuid": cash}
        else:
            assert path.endswith("/json")
            data = {
                "inn": "000000000000" if "/wronginn/" in path else "123456789012",
                "receiptId": "other" if "/wrongid/" in path else path.split("/")[-2],
                "cancellationInfo": {"cancelled": True} if "/void/" in path else None,
                "totalAmount": 1 if "/bad/" in path else 80000,
                "services": [{"name": "iPhone 17", "quantity": 1}],
            }
        return httpx.Response(200, json=data, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "send", transport)

    async def paid():
        order, _ = await submit(send, await product(send))
        number = CatalogCB.unpack(button(order)).purchase_id
        (blocked,) = await send("tax:issue:" + number, uid=admin, callback=True)
        assert "подтверждённая" in blocked.text
        _, _, edited = await send(button(order), uid=admin, callback=True)
        return number, edited

    ref, edited = await paid()
    (denied,) = await send(button(edited, 1), callback=True)
    assert "Доступ запрещён" in denied.text
    _, preview = await send(button(edited, 1), uid=admin, callback=True)
    assert not issued
    _, link, done = await send(button(preview), uid=admin, callback=True)
    assert link.chat_id == uid and link.reply_markup.inline_keyboard[0][0].url.endswith(
        f"/{cash}/print"
    )
    assert "отправлен" in done.rich_message.html
    await send(button(preview), uid=admin, callback=True)
    assert len(issued) == 1
    assert float(issued[0]["totalAmount"]) == 80000
    assert issued[0]["paymentType"] == "CASH"
    ref, edited = await paid()
    for number in ("bad", "wronginn", "wrongid", "void", cash, "../other"):
        (failed,) = await send(f"/receipt {ref} {number}", uid=admin)
        assert (
            "Проверьте привязку" if number == cash else "Чек не отправлен"
        ) in failed.rich_message.html
    link, _ = await send(f"/receipt {ref} online{uid}", uid=admin)
    assert link.chat_id == uid
    await send("tax:issue:" + ref, uid=admin, callback=True)
    assert len(issued) == 1
    ref, edited = await paid()
    for _ in range(2):
        await send("tax:issue:" + ref, uid=admin, callback=True)
    assert len(issued) == 2
    async with sessions.begin() as session:
        row = await session.get(TaxReceipt, ref)
        assert not row.receipt_id
        row.requested_at = now() - timedelta(minutes=3)
    for command in (f"/receipt {ref} restored{uid}", f"/receipt {ref}"):
        link, _ = await send(command, uid=admin)
        assert link.chat_id == uid
    assert len(issued) == 2

    ref, edited = await paid()
    issued.clear()
    cash = f"race{uid}"
    cfg = Settings(
        _env_file=None,
        BOT_TOKEN="demo",
        DB_DSN="demo",
        NALOGO_INN="123456789012",
        NALOGO_PASSWORD="demo",
        NALOGO_CASH_PRODUCTS="p_iphone_17",
    )
    service = Receipts(sessions, cfg)
    outcomes = await asyncio.gather(
        *(service.process(ref, actor, issue=True) for actor in (admin, admin + 1)),
        return_exceptions=True,
    )
    assert len(issued) == 1
    assert sum(isinstance(x, (IntegrityError, ReceiptError)) for x in outcomes) == 1
    assert sum(isinstance(x, tuple) for x in outcomes) == 1
