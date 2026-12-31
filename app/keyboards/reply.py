from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

index_reply_kb = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="🛍 Каталог"),
            KeyboardButton(text="👤 Мой профиль"),
        ],
        [KeyboardButton(text="🧾 Мои заявки"), KeyboardButton(text="❔ Помощь")],
    ],
    resize_keyboard=True,
    one_time_keyboard=False,
)
