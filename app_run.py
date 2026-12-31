import asyncio
import logging

from app.config import Settings
from app.factory import create_app


async def main():
    async with create_app(Settings()) as (bot, dp):
        await bot.delete_webhook(drop_pending_updates=False)
        await dp.start_polling(bot, close_bot_session=False)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
