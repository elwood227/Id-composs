import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from .config import settings
from .db import close_db, init_db
from .handlers import router, set_bot_commands
from .subscriptions import SubscriptionGate


async def main() -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if not any(item.strip().isdigit() for item in settings.admin_ids.split(",")):
        logging.getLogger(__name__).warning("ADMIN_IDS is empty; the admin panel will not be available")
    await init_db()
    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dispatcher = Dispatcher(storage=MemoryStorage())
    gate = SubscriptionGate()
    dispatcher.message.middleware(gate)
    dispatcher.callback_query.middleware(gate)
    dispatcher.include_router(router)
    try:
        await set_bot_commands(bot)
        await dispatcher.start_polling(bot, allowed_updates=dispatcher.resolve_used_update_types())
    finally:
        await bot.session.close()
        await close_db()


if __name__ == "__main__":
    asyncio.run(main())
