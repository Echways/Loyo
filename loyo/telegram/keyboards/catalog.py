from aiogram.filters.callback_data import CallbackData
from aiogram.types import CopyTextButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from loyo.telegram.views import money


class CatalogCB(CallbackData, prefix="catalog"):
    action: str
    node_id: str = ""
    purchase_id: str = ""


class RedeemCB(CallbackData, prefix="redeem"):
    choice: str
    token: str


def catalog_markup(node):
    kb = InlineKeyboardBuilder()
    for item in node["items"]:
        product = item["type"] == "product"
        label = (
            item["title"] + " · " + money(item["price"])
            if product
            else item["title"] + "  ›"
        )
        kb.button(
            text=label,
            callback_data=CatalogCB(
                action="product" if product else "open", node_id=item["id"]
            ),
        )
    if node["parent_id"]:
        kb.button(
            text="‹ Назад",
            callback_data=CatalogCB(action="open", node_id=node["parent_id"]),
        )
    return kb.adjust(1).as_markup()


def redeem_markup(token, limit):
    kb = InlineKeyboardBuilder()
    kb.button(
        text="Без списания" if limit else "Проверить сумму",
        callback_data=RedeemCB(choice="none", token=token),
    )
    if limit:
        kb.button(
            text=f"Списать {limit}", callback_data=RedeemCB(choice="all", token=token)
        )
        kb.button(
            text="Своя сумма", callback_data=RedeemCB(choice="custom", token=token)
        )
    kb.button(text="‹ К товарам", callback_data=RedeemCB(choice="back", token=token))
    return kb.adjust(2 if limit else 1).as_markup()


def checkout_markup(token, *, review=False, can_redeem=True):
    kb = InlineKeyboardBuilder()
    if review:
        kb.button(
            text="Создать заявку", callback_data=RedeemCB(choice="submit", token=token)
        )
    kb.button(
        text="‹ Изменить списание" if can_redeem else "‹ К товару",
        callback_data=RedeemCB(choice="change", token=token),
    )
    kb.button(text="Отмена", callback_data=RedeemCB(choice="cancel", token=token))
    return kb.adjust(1).as_markup()


def number_markup(number):
    kb = InlineKeyboardBuilder()
    kb.button(text="Скопировать номер", copy_text=CopyTextButton(text=number))
    return kb.as_markup()


def confirm_markup(purchase_id):
    kb = InlineKeyboardBuilder()
    kb.button(
        text="Подтвердить оплату",
        callback_data=CatalogCB(action="admin_confirm", purchase_id=purchase_id),
    )
    return kb.as_markup()
