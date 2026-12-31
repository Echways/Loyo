from aiogram.filters.callback_data import CallbackData
from aiogram.utils.keyboard import InlineKeyboardBuilder


class ProfileCB(CallbackData, prefix="user_profile"):
    action: str


def profile_markup(back=False):
    kb = InlineKeyboardBuilder()
    if back:
        kb.button(text="‹ Мой профиль", callback_data=ProfileCB(action="profile"))
    else:
        kb.button(text="Мой ранг", callback_data=ProfileCB(action="rank_progress"))
        kb.button(text="Покупки", callback_data=ProfileCB(action="purchase_history"))
        kb.button(text="Как работают бонусы", callback_data=ProfileCB(action="help"))
    return kb.adjust(2).as_markup()
