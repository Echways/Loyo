from html import escape

from aiogram.types import InputRichMessage


def card(title: str, *paragraphs: str) -> InputRichMessage:
    body = "".join(f"<p>{line}</p>" for line in paragraphs if line)
    return InputRichMessage(
        html=f"<h2>{escape(title)}</h2>{body}", skip_entity_detection=False
    )


def money(amount: int) -> str:
    return f"{amount:,}".replace(",", " ") + " ₽"


def profile(user, rank):
    return card(
        "Мой профиль",
        f"Бонусы · <b>{user.bonus_points}</b>",
        f"{escape(rank.name)} · кешбэк <b>{rank.cashback_percent}%</b>",
        f"Очки ранга · {user.rank_points}",
        f"ID · <code>{user.tg_id}</code>",
    )


def product_view(item, balance):
    return card(
        item["title"],
        escape(item.get("description", "")),
        f"Цена · <b>{money(item['price'])}</b>",
        f"Доступно бонусов · <b>{balance}</b>" if balance else "Бонусов пока нет.",
        "1 бонус = 1 ₽. При списании кешбэк не начисляется."
        if balance
        else "Оплата на кассе.",
    )


def checkout_view(item, amount):
    return card(
        "Проверьте заявку",
        f"{escape(item['title'])} · {money(item['price'])}",
        f"Бонусы к списанию · {amount}",
        f"К оплате на кассе · <b>{money(item['price'] - amount)}</b>",
        "При списании кешбэк не начисляется."
        if amount
        else "Кешбэк по рангу на момент оплаты.",
    )


def receipt(order, title):
    spent = order.payload["price"] - order.price
    return card(
        title,
        f"<b>{escape(order.product_title or 'Товар')}</b>",
        f"Покупатель · <code>{order.user_id}</code>",
        f"Цена · {money(order.payload['price'])}",
        f"Бонусы к списанию · {spent}"
        if order.status == "waiting"
        else f"Списано · {spent}",
        f"К оплате · <b>{money(order.price)}</b>"
        if order.status == "waiting"
        else f"Оплачено · <b>{money(order.price)}</b>",
        f"Заявка · <code>{escape(order.purchase_id)}</code>",
        "Подтвердите только после оплаты."
        if order.status == "waiting"
        else f"Начислено бонусов · <b>{order.awarded_points}</b>",
    )
