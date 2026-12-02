from datetime import datetime, timezone
from sqlalchemy import (JSON, BigInteger, Boolean, DateTime, Float, ForeignKey, Index,
                        Integer, String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

BigInt = BigInteger().with_variant(Integer, "sqlite")

def utcnow() -> datetime:
    return datetime.now(timezone.utc)

def ts() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=utcnow)

class Plan(Base):
    __tablename__ = "plans"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    max_rules: Mapped[int | None] = mapped_column(Integer)
    max_channels: Mapped[int | None] = mapped_column(Integer)
    price: Mapped[float] = mapped_column(Float, default=0)

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tg_user_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    role: Mapped[str] = mapped_column(String(16), default="admin")
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("plans.id"))
    created_at: Mapped[datetime] = ts()

class Subscription(Base):
    __tablename__ = "subscriptions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"))
    status: Mapped[str] = mapped_column(String(16), default="active")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

class Chat(Base):
    __tablename__ = "chats"
    __table_args__ = (UniqueConstraint("owner_id", "tg_chat_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    tg_chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    type: Mapped[str] = mapped_column(String(16))
    title: Mapped[str | None] = mapped_column(String(255))
    role_hint: Mapped[str] = mapped_column(String(8), default="both")
    bot_is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    has_protected_content: Mapped[bool] = mapped_column(Boolean, default=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

class Rule(Base):
    __tablename__ = "rules"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(128))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    mode: Mapped[str] = mapped_column(String(8), default="copy")
    trigger: Mapped[str] = mapped_column(String(8), default="auto")
    delay_seconds: Mapped[int] = mapped_column(Integer, default=0)
    schedule_json: Mapped[dict | None] = mapped_column(JSON)
    media_types_json: Mapped[list | None] = mapped_column(JSON)
    sync_edits: Mapped[bool] = mapped_column(Boolean, default=False)
    sync_deletes: Mapped[bool] = mapped_column(Boolean, default=False)
    dedupe_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = ts()

    sources: Mapped[list["RuleSource"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    destinations: Mapped[list["RuleDestination"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    filters: Mapped[list["RuleFilter"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    transform: Mapped["RuleTransform | None"] = relationship(cascade="all, delete-orphan", uselist=False, lazy="selectin")

class RuleSource(Base):
    __tablename__ = "rule_sources"
    rule_id: Mapped[int] = mapped_column(ForeignKey("rules.id", ondelete="CASCADE"), primary_key=True)
    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.id", ondelete="CASCADE"), primary_key=True)

class RuleDestination(Base):
    __tablename__ = "rule_destinations"
    rule_id: Mapped[int] = mapped_column(ForeignKey("rules.id", ondelete="CASCADE"), primary_key=True)
    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.id", ondelete="CASCADE"), primary_key=True)

class RuleFilter(Base):
    __tablename__ = "rule_filters"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("rules.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(8))
    pattern: Mapped[str] = mapped_column(Text)
    case_sensitive: Mapped[bool] = mapped_column(Boolean, default=False)

class RuleTransform(Base):
    __tablename__ = "rule_transforms"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("rules.id", ondelete="CASCADE"), unique=True)
    header_text: Mapped[str | None] = mapped_column(Text)
    footer_text: Mapped[str | None] = mapped_column(Text)
    caption_override: Mapped[str | None] = mapped_column(Text)
    remove_links: Mapped[bool] = mapped_column(Boolean, default=False)
    remove_hashtags: Mapped[bool] = mapped_column(Boolean, default=False)
    remove_words_json: Mapped[list | None] = mapped_column(JSON)
    replace_pairs_json: Mapped[list | None] = mapped_column(JSON)

class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_status_run_at", "status", "run_at"),)
    id: Mapped[int] = mapped_column(BigInt, primary_key=True, autoincrement=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("rules.id", ondelete="CASCADE"), index=True)
    src_chat_id: Mapped[int] = mapped_column(BigInteger)
    src_msg_ids: Mapped[list] = mapped_column(JSON)
    dst_chat_id: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(12), default="pending")
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    locked_by: Mapped[str | None] = mapped_column(String(64))
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = ts()

class MessageMap(Base):
    __tablename__ = "message_map"
    __table_args__ = (
        UniqueConstraint("rule_id", "src_chat_id", "src_msg_id", "dst_chat_id"),
        Index("ix_message_map_src", "src_chat_id", "src_msg_id"),
    )
    id: Mapped[int] = mapped_column(BigInt, primary_key=True, autoincrement=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("rules.id", ondelete="CASCADE"))
    src_chat_id: Mapped[int] = mapped_column(BigInteger)
    src_msg_id: Mapped[int] = mapped_column(BigInteger)
    dst_chat_id: Mapped[int] = mapped_column(BigInteger)
    dst_msg_id: Mapped[int] = mapped_column(BigInteger)
    mode: Mapped[str] = mapped_column(String(8))
    created_at: Mapped[datetime] = ts()

class DedupeHash(Base):
    __tablename__ = "dedupe_hashes"
    rule_id: Mapped[int] = mapped_column(ForeignKey("rules.id", ondelete="CASCADE"), primary_key=True)
    dst_chat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    content_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    first_seen_at: Mapped[datetime] = ts()

class ForwardLog(Base):
    __tablename__ = "forward_logs"
    __table_args__ = (Index("ix_forward_logs_ts", "ts"),)
    id: Mapped[int] = mapped_column(BigInt, primary_key=True, autoincrement=True)
    job_id: Mapped[int | None] = mapped_column(BigInteger)
    rule_id: Mapped[int | None] = mapped_column(Integer)
    src_chat_id: Mapped[int] = mapped_column(BigInteger)
    src_msg_id: Mapped[int | None] = mapped_column(BigInteger)
    dst_chat_id: Mapped[int] = mapped_column(BigInteger)
    dst_msg_id: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(16))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_msg: Mapped[str | None] = mapped_column(Text)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    ts: Mapped[datetime] = ts()

class StatsDaily(Base):
    __tablename__ = "stats_daily"
    date: Mapped[str] = mapped_column(String(10), primary_key=True)
    rule_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    forwarded: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    skipped_dupe: Mapped[int] = mapped_column(Integer, default=0)
    skipped_filter: Mapped[int] = mapped_column(Integer, default=0)

class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)

class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict | None] = mapped_column(JSON)
    ts: Mapped[datetime] = ts()
