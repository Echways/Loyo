from aiogram.filters.callback_data import CallbackData
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.views import money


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


def redeem_markup(token, custom=False):
    kb = InlineKeyboardBuilder()
    if not custom:
        for label, choice in (
            ("Без списания", "none"),
            ("Списать максимум", "all"),
            ("Своя сумма", "custom"),
        ):
            kb.button(text=label, callback_data=RedeemCB(choice=choice, token=token))
    kb.button(text="Отмена", callback_data=RedeemCB(choice="cancel", token=token))
    return kb.adjust(2).as_markup()


def confirm_markup(purchase_id):
    kb = InlineKeyboardBuilder()
    kb.button(
        text="Подтвердить оплату",
        callback_data=CatalogCB(action="admin_confirm", purchase_id=purchase_id),
    )
    return kb.as_markup()
