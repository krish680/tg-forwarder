import logging
from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message
from sqlalchemy import select, delete, func

from app.db.models import User, Chat, Rule, RuleSource, RuleDestination, RuleFilter, RuleTransform, ForwardLog, Job
from app.db.session import get_sessionmaker
from app.config import get_settings
from app.services.dispatcher import handle_incoming_message

router = Router(name="phase4-handlers")
logger = logging.getLogger("app.bot.handlers")

def _is_private(message: Message) -> bool:
    return bool(message.chat and message.chat.type == "private")

async def _ensure_user(session, tg_user_id: int) -> User:
    result = await session.execute(select(User).where(User.tg_user_id == tg_user_id))
    user = result.scalar_one_or_none()
    if user is None:
        user = User(tg_user_id=tg_user_id, role="admin")
        session.add(user)
        await session.flush()
    return user

async def _check_admin(message: Message) -> bool:
    admin_ids = get_settings().admin_ids
    if admin_ids and message.from_user and message.from_user.id not in admin_ids:
        await message.answer("⚠️ Access denied. Your Telegram ID is not listed in ADMIN_IDS.")
        return False
    return True

@router.message(Command("start"))
async def start_cmd(message: Message):
    if not _is_private(message): return
    msg = (
        "🚀 <b>Telegram Forwarder Bot — Phase 4 (Dashboard Edition)</b>\n\n"
        "Welcome! Your automatic message forwarding system & web dashboard are active.\n\n"
        "<b>Web Dashboard:</b>\n"
        "• Access at: <code>http://localhost:8080/dashboard</code>\n\n"
        "<b>Channels Management:</b>\n"
        "• /addsource @channel — Register source channel\n"
        "• /adddest @channel — Register destination channel\n"
        "• /chats — View registered channels\n"
        "• /removechat CHAT_ID — Remove registered channel\n\n"
        "<b>Rule & Forwarding Management:</b>\n"
        "• /rules — View forwarding rules\n"
        "• /addrule SourceID DestID — Link source to destination\n"
        "• /delrule RULE_ID — Delete rule\n"
        "• /pause RULE_ID / /resume RULE_ID — Toggle rule\n\n"
        "<b>Monitoring & System:</b>\n"
        "• /myid — Get Telegram User ID\n"
        "• /logs — View recent forwarding history\n"
        "• /stats — View system statistics"
    )
    await message.answer(msg, parse_mode="HTML")

@router.message(Command("help"))
async def help_cmd(message: Message):
    await start_cmd(message)

@router.message(Command("myid"))
async def myid_cmd(message: Message):
    if _is_private(message) and message.from_user:
        await message.answer(f"🆔 Your Telegram User ID: <code>{message.from_user.id}</code>", parse_mode="HTML")

async def _add_channel(message: Message, command: CommandObject, role: str, bot):
    if not _is_private(message) or not await _check_admin(message): return
    target = (command.args or "").strip()
    if not target:
        await message.answer(f"Usage: /add{role} @channel_username or channel_id")
        return
    try:
        chat = await bot.get_chat(target)
        if chat.type != "channel":
            await message.answer("⚠️ Please specify a Telegram channel.")
            return
        me = await bot.get_me()
        member = await bot.get_chat_member(chat.id, me.id)
        if member.status not in ("administrator", "creator"):
            await message.answer("⚠️ Please promote the bot to Administrator in that channel first.")
            return
    except Exception as exc:
        await message.answer(f"❌ Failed to verify channel: {type(exc).__name__}: {exc}")
        return

    Session = get_sessionmaker()
    async with Session() as session:
        user = await _ensure_user(session, message.from_user.id)
        res = await session.execute(select(Chat).where(Chat.owner_id == user.id, Chat.tg_chat_id == chat.id))
        row = res.scalar_one_or_none()
        if not row:
            row = Chat(owner_id=user.id, tg_chat_id=chat.id, type=chat.type, title=chat.title, role_hint=role, bot_is_admin=True)
            session.add(row)
        else:
            row.role_hint = role if row.role_hint == role else "both"
            row.title = chat.title
            row.bot_is_admin = True
        await session.commit()
        db_chat_id = row.id
    await message.answer(f"✅ Registered <b>{chat.title or target}</b> as <code>{role}</code>.\nDB Chat ID: <code>{db_chat_id}</code> | TG ID: <code>{chat.id}</code>", parse_mode="HTML")

@router.message(Command("addsource"))
async def add_source(message: Message, command: CommandObject, bot):
    await _add_channel(message, command, "source", bot)

@router.message(Command("adddest"))
async def add_dest(message: Message, command: CommandObject, bot):
    await _add_channel(message, command, "dest", bot)

@router.message(Command("chats"))
async def list_chats(message: Message):
    if not _is_private(message) or not await _check_admin(message): return
    Session = get_sessionmaker()
    async with Session() as session:
        user = await _ensure_user(session, message.from_user.id)
        res = await session.execute(select(Chat).where(Chat.owner_id == user.id).order_by(Chat.title))
        chats = res.scalars().all()

    if not chats:
        await message.answer("No registered channels. Use /addsource or /adddest to add channels.")
        return

    msg_lines = ["📋 <b>Registered Channels:</b>"]
    for c in chats:
        msg_lines.append(f"• <b>DB ID: {c.id}</b> | {c.title or 'Untitled'} [{c.role_hint.upper()}]\n  TG ID: <code>{c.tg_chat_id}</code>")
    await message.answer("\n\n".join(msg_lines), parse_mode="HTML")

@router.message(Command("removechat"))
async def remove_chat(message: Message, command: CommandObject):
    if not _is_private(message) or not await _check_admin(message): return
    try:
        chat_db_id = int((command.args or "").strip())
    except ValueError:
        await message.answer("Usage: /removechat DB_CHAT_ID")
        return
    Session = get_sessionmaker()
    async with Session() as session:
        user = await _ensure_user(session, message.from_user.id)
        res = await session.execute(delete(Chat).where(Chat.owner_id == user.id, Chat.id == chat_db_id))
        await session.commit()
    await message.answer("✅ Channel removed from database." if res.rowcount else "❌ Channel DB ID not found.")

@router.message(Command("addrule"))
async def add_rule(message: Message, command: CommandObject):
    if not _is_private(message) or not await _check_admin(message): return
    args = (command.args or "").strip().split()
    if len(args) < 2:
        await message.answer("Usage: /addrule SOURCE_DB_ID DEST_DB_ID [RULE_NAME]")
        return
    try:
        src_db_id, dst_db_id = int(args[0]), int(args[1])
        rule_name = " ".join(args[2:]) if len(args) > 2 else f"Rule {src_db_id}->{dst_db_id}"
    except ValueError:
        await message.answer("⚠️ Source and Destination DB IDs must be integers.")
        return

    Session = get_sessionmaker()
    async with Session() as session:
        user = await _ensure_user(session, message.from_user.id)
        src = (await session.execute(select(Chat).where(Chat.id == src_db_id, Chat.owner_id == user.id))).scalar_one_or_none()
        dst = (await session.execute(select(Chat).where(Chat.id == dst_db_id, Chat.owner_id == user.id))).scalar_one_or_none()
        if not src or not dst:
            await message.answer("❌ Invalid Source or Destination DB ID.")
            return

        rule = Rule(owner_id=user.id, name=rule_name, enabled=True, mode="copy")
        session.add(rule)
        await session.flush()
        session.add(RuleSource(rule_id=rule.id, chat_id=src.id))
        session.add(RuleDestination(rule_id=rule.id, chat_id=dst.id))
        await session.commit()
        rid = rule.id

    await message.answer(f"✅ Rule #{rid} created: <b>{src.title}</b> ➡️ <b>{dst.title}</b>", parse_mode="HTML")

@router.message(Command("rules"))
async def list_rules(message: Message):
    if not _is_private(message) or not await _check_admin(message): return
    Session = get_sessionmaker()
    async with Session() as session:
        user = await _ensure_user(session, message.from_user.id)
        res = await session.execute(select(Rule).where(Rule.owner_id == user.id).order_by(Rule.id))
        rules = res.scalars().all()

        if not rules:
            await message.answer("No active forwarding rules. Use /addrule or Web Dashboard to create one.")
            return

        lines = ["⚡ <b>Forwarding Rules:</b>"]
        for r in rules:
            status = "🟢 ACTIVE" if r.enabled else "🔴 PAUSED"
            src_names = ", ".join([str(s.chat_id) for s in r.sources])
            dst_names = ", ".join([str(d.chat_id) for d in r.destinations])
            delay = f"{r.delay_seconds}s delay" if r.delay_seconds else "Instant"
            lines.append(f"• <b>Rule #{r.id}</b> ({r.name}) [{status}]\n  Sources: DB IDs ({src_names}) ➡️ Dests: DB IDs ({dst_names})\n  Delay: {delay} | Dedupe: {'ON' if r.dedupe_enabled else 'OFF'}")

    await message.answer("\n\n".join(lines), parse_mode="HTML")

@router.message(Command("pause"))
async def pause_rule(message: Message, command: CommandObject):
    if not _is_private(message) or not await _check_admin(message): return
    try: rid = int((command.args or "").strip())
    except: await message.answer("Usage: /pause RULE_ID"); return
    Session = get_sessionmaker()
    async with Session() as session:
        user = await _ensure_user(session, message.from_user.id)
        r = (await session.execute(select(Rule).where(Rule.id == rid, Rule.owner_id == user.id))).scalar_one_or_none()
        if r: r.enabled = False; await session.commit(); await message.answer(f"🔴 Rule #{rid} paused.")
        else: await message.answer("❌ Rule not found.")

@router.message(Command("resume"))
async def resume_rule(message: Message, command: CommandObject):
    if not _is_private(message) or not await _check_admin(message): return
    try: rid = int((command.args or "").strip())
    except: await message.answer("Usage: /resume RULE_ID"); return
    Session = get_sessionmaker()
    async with Session() as session:
        user = await _ensure_user(session, message.from_user.id)
        r = (await session.execute(select(Rule).where(Rule.id == rid, Rule.owner_id == user.id))).scalar_one_or_none()
        if r: r.enabled = True; await session.commit(); await message.answer(f"🟢 Rule #{rid} resumed.")
        else: await message.answer("❌ Rule not found.")

@router.message(Command("delrule"))
async def del_rule(message: Message, command: CommandObject):
    if not _is_private(message) or not await _check_admin(message): return
    try: rid = int((command.args or "").strip())
    except: await message.answer("Usage: /delrule RULE_ID"); return
    Session = get_sessionmaker()
    async with Session() as session:
        user = await _ensure_user(session, message.from_user.id)
        res = await session.execute(delete(Rule).where(Rule.id == rid, Rule.owner_id == user.id))
        await session.commit()
    await message.answer(f"🗑 Rule #{rid} deleted." if res.rowcount else "❌ Rule not found.")

@router.message(Command("logs"))
async def view_logs(message: Message):
    if not _is_private(message) or not await _check_admin(message): return
    Session = get_sessionmaker()
    async with Session() as session:
        res = await session.execute(select(ForwardLog).order_by(ForwardLog.id.desc()).limit(10))
        logs = res.scalars().all()
    if not logs: await message.answer("No log records found."); return
    lines = ["📊 <b>Recent Forwarding Activity:</b>"]
    for l in logs:
        st = "✅ SUCCESS" if l.status == "success" else f"❌ {l.status.upper()}"
        lines.append(f"• #{l.id} | Rule {l.rule_id} | {st}\n  Src: <code>{l.src_chat_id}</code> ➡️ Dst: <code>{l.dst_chat_id}</code>\n  Latency: {l.latency_ms or 0}ms")
    await message.answer("\n\n".join(lines), parse_mode="HTML")

@router.message(Command("stats"))
async def view_stats(message: Message):
    if not _is_private(message) or not await _check_admin(message): return
    Session = get_sessionmaker()
    async with Session() as session:
        total_rules = (await session.execute(select(func.count(Rule.id)))).scalar() or 0
        total_chats = (await session.execute(select(func.count(Chat.id)))).scalar() or 0
        total_success = (await session.execute(select(func.count(ForwardLog.id)).where(ForwardLog.status == "success"))).scalar() or 0
        total_failed = (await session.execute(select(func.count(ForwardLog.id)).where(ForwardLog.status == "failed"))).scalar() or 0
        total_dupes = (await session.execute(select(func.count(ForwardLog.id)).where(ForwardLog.status == "skipped_dupe"))).scalar() or 0

    await message.answer(
        f"📈 <b>System Statistics:</b>\n\n"
        f"• Active Rules: <b>{total_rules}</b>\n"
        f"• Registered Channels: <b>{total_chats}</b>\n"
        f"• Total Messages Forwarded: <b>{total_success}</b>\n"
        f"• Duplicates Prevented: <b>{total_dupes}</b>\n"
        f"• Failed Deliveries: <b>{total_failed}</b>",
        parse_mode="HTML"
    )

@router.channel_post()
async def auto_forward_channel_post(message: Message, bot):
    Session = get_sessionmaker()
    async with Session() as session:
        await handle_incoming_message(message, session, bot)
