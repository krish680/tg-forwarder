import asyncio
import logging
from datetime import datetime, timezone
from sqlalchemy import select
from aiogram import Bot
from app.db.session import get_sessionmaker
from app.db.models import Job
from app.services.executor import process_job

logger = logging.getLogger("app.services.worker")

async def run_queue_worker(bot: Bot, stop_event: asyncio.Event):
    logger.info("Starting background queue worker loop...")
    while not stop_event.is_set():
        try:
            Session = get_sessionmaker()
            async with Session() as session:
                now = datetime.now(timezone.utc)
                result = await session.execute(
                    select(Job)
                    .where(Job.status == "pending", Job.run_at <= now)
                    .order_by(Job.run_at)
                    .limit(5)
                )
                jobs = result.scalars().all()

                for job in jobs:
                    await process_job(bot, session, job)

        except Exception as exc:
            logger.error(f"Error in queue worker iteration: {exc}")

        await asyncio.sleep(1.0)
