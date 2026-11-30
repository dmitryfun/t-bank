from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import (
    BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, utcnow


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(String, default="demo")
    # Ключ идемпотентности от клиента: двойной клик / повтор после обрыва сети не создаст второй заказ.
    idempotency_key: Mapped[str] = mapped_column(String, unique=True)
    request_hash: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, index=True)
    strategy: Mapped[str] = mapped_column(String)               # HOLD_THEN_CONFIRM | SEQUENTIAL
    replacement_policy: Mapped[str] = mapped_column(String)     # ASK | AUTO | NONE
    trip: Mapped[dict] = mapped_column(JSONB)
    total_amount: Mapped[int] = mapped_column(Integer)
    hold_amount: Mapped[int] = mapped_column(Integer)
    captured_amount: Mapped[int | None] = mapped_column(Integer, nullable=True)
    penalty_amount: Mapped[int] = mapped_column(Integer, default=0)
    offer: Mapped[dict | None] = mapped_column(JSONB, nullable=True)   # предложенная замена отеля
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    deadline_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    decision_deadline_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    steps: Mapped[list["Step"]] = relationship(
        back_populates="order", order_by="(Step.seq, Step.revision)", lazy="selectin"
    )


class Step(Base):
    __tablename__ = "order_steps"
    __table_args__ = (
        UniqueConstraint("order_id", "type", "revision", name="uq_step_type_revision"),
        Index("ix_steps_ready", "status", "next_attempt_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    seq: Mapped[int] = mapped_column(Integer)
    critical: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String, default="WAITING")
    title: Mapped[str] = mapped_column(String, default="")
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    price: Mapped[int] = mapped_column(Integer, default=0)
    # Детерминированные ключи для поставщика: вычислены до первого вызова и не меняются между попытками.
    book_idem_key: Mapped[str] = mapped_column(String)
    cancel_idem_key: Mapped[str] = mapped_column(String)
    supplier_ref: Mapped[str | None] = mapped_column(String, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    comp_attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    locked_by: Mapped[str | None] = mapped_column(String, nullable=True)
    locked_until: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    penalty: Mapped[int] = mapped_column(Integer, default=0)
    # Попытки кончились, а результат так и не известен: шаг превентивно отменяется по ключу.
    abandoned: Mapped[bool] = mapped_column(Boolean, default=False)
    resolved_by_lookup: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    order: Mapped[Order] = relationship(back_populates="steps")


class Event(Base):
    """Журнал событий заказа (он же outbox для уведомлений)."""
    __tablename__ = "order_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True, nullable=True)
    step_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    step_type: Mapped[str | None] = mapped_column(String, nullable=True)
    type: Mapped[str] = mapped_column(String)
    level: Mapped[str] = mapped_column(String, default="info")
    message: Mapped[str] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(String, default="api")
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    published_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeat"

    worker_id: Mapped[str] = mapped_column(String, primary_key=True)
    started_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    steps_done: Mapped[int] = mapped_column(Integer, default=0)


class OrderAudit(Base):
    """Результат независимой проверки заказа аудитором (отдельный процесс, см. auditor.py)."""
    __tablename__ = "order_audits"

    order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    order_status: Mapped[str] = mapped_column(String)          # статус заказа на момент проверки
    ok: Mapped[bool] = mapped_column(Boolean)
    checks: Mapped[list] = mapped_column(JSONB, default=list)  # [{id, title, ok, detail}]
    covers: Mapped[list] = mapped_column(JSONB, default=list)  # какие требования кейса заказ продемонстрировал
    audited_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DemoFlag(Base):
    __tablename__ = "demo_flags"

    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[str] = mapped_column(String)
