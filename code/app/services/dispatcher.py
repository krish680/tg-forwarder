import asyncio
import logging
from datetime import datetime, timezone, timedelta
from sqlalchemy import select
from aiogram.types import Message
from app.db.models import Rule, RuleSource, Chat, Job, ForwardLog
from app.services.filters import check_keyword_filters

logger = logging.getLogger("app.services.dispatcher")

ALBUM_BUFFER = {}

async def handle_incoming_message(message: Message, session, bot):
    chat_id = message.chat.id
    
    res_chat = await session.execute(select(Chat).where(Chat.tg_chat_id == chat_id))
    db_chat = res_chat.scalar_one_or_none()
    if not db_chat:
        return

    res_rules = await session.execute(
        select(Rule)
        .join(RuleSource, RuleSource.rule_id == Rule.id)
        .where(RuleSource.chat_id == db_chat.id, Rule.enabled == True)
    )
    rules = res_rules.scalars().all()
    if not rules:
        return

    msg_text = message.caption or message.text or ""

    for rule in rules:
        allowed, reason = check_keyword_filters(msg_text, rule.filters)
        if not allowed:
            for dest in rule.destinations:
                res_dchat = await session.execute(select(Chat).where(Chat.id == dest.chat_id))
                dchat = res_dchat.scalar_one_or_none()
                if dchat:
                    session.add(ForwardLog(
                        rule_id=rule.id, src_chat_id=chat_id, src_msg_id=message.message_id,
                        dst_chat_id=dchat.tg_chat_id, status="skipped_filter", error_msg=reason
                    ))
            await session.commit()
            continue

        run_at = datetime.now(timezone.utc)
        if rule.delay_seconds > 0:
            run_at = run_at + timedelta(seconds=rule.delay_seconds)

        media_group_id = message.media_group_id
        for dest in rule.destinations:
            res_dchat = await session.execute(select(Chat).where(Chat.id == dest.chat_id))
            dchat = res_dchat.scalar_one_or_none()
            if not dchat:
                continue

            if media_group_id:
                key = f"{rule.id}:{chat_id}:{media_group_id}:{dchat.tg_chat_id}"
                if key not in ALBUM_BUFFER:
                    ALBUM_BUFFER[key] = {
                        "rule_id": rule.id, "src_chat_id": chat_id, "dst_chat_id": dchat.tg_chat_id,
                        "msg_ids": [message.message_id], "run_at": run_at
                    }
                    asyncio.create_task(_flush_album_buffer(key, session))
                else:
                    if message.message_id not in ALBUM_BUFFER[key]["msg_ids"]:
                        ALBUM_BUFFER[key]["msg_ids"].append(message.message_id)
            else:
                job = Job(
                    rule_id=rule.id, src_chat_id=chat_id, src_msg_ids=[message.message_id],
                    dst_chat_id=dchat.tg_chat_id, status="pending", run_at=run_at
                )
                session.add(job)
                await session.commit()

async def _flush_album_buffer(key: str, session):
    await asyncio.sleep(1.2)
    data = ALBUM_BUFFER.pop(key, None)
    if data:
        job = Job(
            rule_id=data["rule_id"], src_chat_id=data["src_chat_id"],
            src_msg_ids=data["msg_ids"], dst_chat_id=data["dst_chat_id"],
            status="pending", run_at=data["run_at"]
        )
        session.add(job)
        await session.commit()
