import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from app.config import get_settings
from app.db.migrate import upgrade_head
from app.db.session import dispose_engine, get_engine
from app.core.logging import setup_logging
from app.bot.handlers import router
from app.services.worker import run_queue_worker

async def main():
    settings = get_settings()
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN is missing. Add it to .env first.")
    setup_logging(settings.log_level, settings.log_json)
    await asyncio.to_thread(upgrade_head)
    get_engine()
    
    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)
    
    stop_event = asyncio.Event()
    worker_task = asyncio.create_task(run_queue_worker(bot, stop_event))

    try:
        me = await bot.get_me()
        logging.getLogger("app.bot").info("Connected as @%s", me.username)
        print(f"Connected as @{me.username}. Bot polling & Phase 4 Queue Worker active; press Ctrl+C to stop.")
        await dp.start_polling(bot)
    finally:
        stop_event.set()
        await worker_task
        await bot.session.close()
        await dispose_engine()

if __name__ == "__main__":
    asyncio.run(main())
