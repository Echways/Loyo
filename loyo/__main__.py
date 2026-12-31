import asyncio
import logging

from loyo.config import Settings
from loyo.factory import create_app


async def main():
    async with create_app(Settings()) as (bot, dp):
        await bot.delete_webhook(drop_pending_updates=False)
        await dp.start_polling(bot, close_bot_session=False)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    # Receipt URLs contain personal identifiers.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("nalogo").setLevel(logging.ERROR)
    asyncio.run(main())
