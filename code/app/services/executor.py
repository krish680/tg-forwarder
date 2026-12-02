import asyncio
import hashlib
import logging
import time
from aiogram import Bot
from aiogram.exceptions import TelegramRetryAfter, TelegramAPIError
from sqlalchemy import select
from app.db.models import Rule, Chat, Job, ForwardLog, MessageMap, DedupeHash

logger = logging.getLogger("app.services.executor")

async def process_job(bot: Bot, session, job: Job) -> bool:
    result = await session.execute(select(Rule).where(Rule.id == job.rule_id))
    rule = result.scalar_one_or_none()

    if not rule or not rule.enabled:
        job.status = "cancelled"
        job.last_error = "Rule disabled or deleted"
        await session.commit()
        return True

    start_time = time.monotonic()
    dst_chat_id = job.dst_chat_id
    src_chat_id = job.src_chat_id
    src_msg_ids = job.src_msg_ids

    try:
        if len(src_msg_ids) == 1:
            src_msg_id = src_msg_ids[0]

            if rule.dedupe_enabled:
                existing = await session.execute(
                    select(MessageMap).where(
                        MessageMap.rule_id == rule.id,
                        MessageMap.src_chat_id == src_chat_id,
                        MessageMap.src_msg_id == src_msg_id,
                        MessageMap.dst_chat_id == dst_chat_id
                    )
                )
                if existing.scalar_one_or_none():
                    job.status = "done"
                    session.add(ForwardLog(
                        job_id=job.id, rule_id=rule.id, src_chat_id=src_chat_id,
                        src_msg_id=src_msg_id, dst_chat_id=dst_chat_id, status="skipped_dupe"
                    ))
                    await session.commit()
                    return True

            if rule.mode == "forward":
                sent = await bot.forward_message(chat_id=dst_chat_id, from_chat_id=src_chat_id, message_id=src_msg_id)
                dst_msg_id = sent.message_id
            else:
                copied = await bot.copy_message(chat_id=dst_chat_id, from_chat_id=src_chat_id, message_id=src_msg_id)
                dst_msg_id = copied.message_id

            session.add(MessageMap(
                rule_id=rule.id, src_chat_id=src_chat_id, src_msg_id=src_msg_id,
                dst_chat_id=dst_chat_id, dst_msg_id=dst_msg_id, mode=rule.mode
            ))

        else:
            sent_msgs = await bot.copy_messages(chat_id=dst_chat_id, from_chat_id=src_chat_id, message_ids=src_msg_ids)
            for s_id, sent_item in zip(src_msg_ids, sent_msgs):
                session.add(MessageMap(
                    rule_id=rule.id, src_chat_id=src_chat_id, src_msg_id=s_id,
                    dst_chat_id=dst_chat_id, dst_msg_id=sent_item.message_id, mode=rule.mode
                ))
            dst_msg_id = sent_msgs[0].message_id

        latency = int((time.monotonic() - start_time) * 1000)
        job.status = "done"
        session.add(ForwardLog(
            job_id=job.id, rule_id=rule.id, src_chat_id=src_chat_id,
            src_msg_id=src_msg_ids[0], dst_chat_id=dst_chat_id, dst_msg_id=dst_msg_id,
            status="success", latency_ms=latency
        ))
        await session.commit()
        return True

    except TelegramRetryAfter as e:
        job.attempts += 1
        job.status = "pending"
        job.last_error = f"FloodWait limit: sleep {e.retry_after}s"
        logger.warning(f"FloodWait encountered for job {job.id}: retry after {e.retry_after}s")
        await session.commit()
        await asyncio.sleep(e.retry_after)
        return False

    except Exception as exc:
        job.attempts += 1
        job.last_error = f"{type(exc).__name__}: {str(exc)}"
        if job.attempts >= 3:
            job.status = "failed"
            session.add(ForwardLog(
                job_id=job.id, rule_id=rule.id, src_chat_id=src_chat_id,
                src_msg_id=src_msg_ids[0], dst_chat_id=dst_chat_id, status="failed",
                error_code=type(exc).__name__, error_msg=str(exc)
            ))
        else:
            job.status = "pending"
        await session.commit()
        return False
