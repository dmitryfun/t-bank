from __future__ import annotations

import datetime as dt
import os
import time

from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://ttrips:ttrips@localhost:5433/ttrips")
SIM_URL = os.getenv("SIM_URL", "http://localhost:8001")

SUPPLIER_TIMEOUT = float(os.getenv("SUPPLIER_TIMEOUT", "2.5"))  # таймаут вызова поставщика, с
LEASE_SECONDS = 20            # аренда шага воркером
HEARTBEAT_STALE_SECONDS = 4   # воркер без heartbeat дольше этого считается мёртвым
MAX_BOOK_ATTEMPTS = 5         # попыток прямого шага (включая проверки статуса)
MAX_CANCEL_ATTEMPTS = 5       # попыток компенсации, дальше ручной разбор
DECISION_SECONDS = 120        # сколько ждём решения клиента по замене отеля
ORDER_DEADLINE_SECONDS = 600  # заказ не может оформляться дольше этого
HOLD_RESERVE = 0.15           # запас холда на случай более дорогой замены

engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=10, max_overflow=20)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def init_db() -> None:
    from . import models  # noqa: F401  регистрирует таблицы

    for _ in range(60):
        try:
            with engine.begin() as c:
                c.execute(text("SELECT pg_advisory_xact_lock(4242)"))
                Base.metadata.create_all(c)
            return
        except OperationalError:
            time.sleep(1)
    raise RuntimeError("Нет соединения с БД")
