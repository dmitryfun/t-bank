"""Имитаторы внешних поставщиков: авиакомпания, гостиница, трансфер, страховка и банк.

У всех поставщиков один контракт:
  POST /{s}/bookings                  создать бронь (заголовок Idempotency-Key обязателен)
  GET  /{s}/bookings?idempotency_key= запрос статуса по нашему ключу (200 или 404)
  GET  /{s}/bookings/{id}             бронь по номеру
  POST /{s}/bookings/cancel           отмена по ключу исходной брони (идемпотентна)
  POST /{s}/bookings/{id}/issue       выписка билета (только airline)
  POST /{s}/bookings/{id}/capture     списание удержанных денег (только bank)

Поставщик идемпотентен: повтор POST с тем же ключом возвращает ту же бронь.
«Панель хаоса» (/sim/chaos) позволяет заставить любого поставщика отказывать,
тормозить, падать с 5xx или отвечать таймаутом, когда бронь на самом деле создана.
"""
from __future__ import annotations

import datetime as dt
import os
import random
import secrets
import string
import threading
import time
from typing import Any

from fastapi import Body, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import (
    BigInteger, DateTime, Float, Integer, String, Text, UniqueConstraint,
    create_engine, delete, select, text,
)
from sqlalchemy.dialects.postgresql import JSONB, insert as pg_insert
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from . import inventory

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://ttrips:ttrips@localhost:5433/ttrips")
TIMEOUT_SLEEP = float(os.getenv("SIM_TIMEOUT_SLEEP", "5"))   # дольше, чем таймаут оркестратора
LATE_DELAY = float(os.getenv("SIM_LATE_DELAY", "8"))

engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=20, max_overflow=40)
Session = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Booking(Base):
    __tablename__ = "sim_bookings"
    __table_args__ = (UniqueConstraint("supplier", "idem_key", name="uq_sim_supplier_idem"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    supplier: Mapped[str] = mapped_column(String, index=True)
    idem_key: Mapped[str] = mapped_column(String)
    order_ref: Mapped[str | None] = mapped_column(String, index=True)
    step_ref: Mapped[str | None] = mapped_column(String)
    offer_id: Mapped[str | None] = mapped_column(String)
    title: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String)
    amount: Mapped[int] = mapped_column(Integer, default=0)
    penalty: Mapped[int] = mapped_column(Integer, default=0)
    charged: Mapped[int] = mapped_column(Integer, default=0)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Req(Base):
    """Журнал всех входящих запросов: «запросов было 3, бронь одна»."""
    __tablename__ = "sim_requests"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    supplier: Mapped[str] = mapped_column(String, index=True)
    op: Mapped[str] = mapped_column(String)
    idem_key: Mapped[str | None] = mapped_column(String)
    order_ref: Mapped[str | None] = mapped_column(String, index=True)
    booking_id: Mapped[str | None] = mapped_column(String)
    mode: Mapped[str] = mapped_column(String)
    http_status: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Chaos(Base):
    __tablename__ = "sim_chaos"

    supplier: Mapped[str] = mapped_column(String, primary_key=True)
    op: Mapped[str] = mapped_column(String, primary_key=True)
    mode: Mapped[str] = mapped_column(String, default="OK")
    remaining: Mapped[int | None] = mapped_column(Integer, nullable=True)   # None = всегда
    probability: Mapped[float] = mapped_column(Float, default=1.0)
    delay_ms: Mapped[int] = mapped_column(Integer, default=0)


class TargetedRule(Base):
    """Одноразовый сбой, привязанный к конкретному заказу (выбор «для жюри» в клиенте)."""
    __tablename__ = "sim_targeted"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_ref: Mapped[str] = mapped_column(String, index=True)
    supplier: Mapped[str] = mapped_column(String)
    op: Mapped[str] = mapped_column(String)
    mode: Mapped[str] = mapped_column(String)
    remaining: Mapped[int] = mapped_column(Integer, default=1)


SUPPLIERS = ["airline", "hotel", "transfer", "insurance", "bank"]
SUPPLIER_NAMES = {
    "airline": "Авиакомпания",
    "hotel": "Гостиница",
    "transfer": "Трансфер",
    "insurance": "Страховая",
    "bank": "Банк (платёжный шлюз)",
}
PREFIX = {"airline": "AIR", "hotel": "HTL", "transfer": "TRF", "insurance": "INS", "bank": "PAY"}
OPS = ["book", "cancel", "action", "alternatives"]

MODES = {
    "OK": "Работает штатно",
    "SLOW": "Медленно (задержка)",
    "REJECT": "Отказ (409, нет мест)",
    "ERROR_5XX": "Ошибка 503, ничего не сделано",
    "TIMEOUT_BUT_BOOKED": "Таймаут, но бронь создана",
    "TIMEOUT_NOT_BOOKED": "Таймаут, брони нет",
    "LATE_CONFIRM": "Таймаут, бронь появится позже",
    "NO_ALTERNATIVES": "Нет вариантов замены",
    "CHAOS": "Случайный сбой с вероятностью",
}
CHAOS_POOL = {
    "book": ["ERROR_5XX", "TIMEOUT_BUT_BOOKED", "TIMEOUT_NOT_BOOKED", "LATE_CONFIRM", "SLOW"],
    "cancel": ["ERROR_5XX", "TIMEOUT_BUT_BOOKED", "TIMEOUT_NOT_BOOKED"],
    "action": ["ERROR_5XX", "TIMEOUT_BUT_BOOKED", "TIMEOUT_NOT_BOOKED"],
    "alternatives": ["NO_ALTERNATIVES"],
}

ACTIVE_STATUSES = {"CONFIRMED", "HELD", "ISSUED", "CAPTURED"}


def init_db() -> None:
    for _ in range(60):
        try:
            with engine.begin() as c:
                c.execute(text("SELECT pg_advisory_xact_lock(4243)"))
                Base.metadata.create_all(c)
            return
        except OperationalError:
            time.sleep(1)
    raise RuntimeError("Нет соединения с БД")


app = FastAPI(title="Т-Путешествия · имитаторы поставщиков", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.on_event("startup")
def _startup() -> None:
    init_db()
    apply_preset("normal")


# ---------------------------------------------------------------- хаос

def take_mode(supplier: str, op: str, order_ref: str | None = None) -> tuple[str, int]:
    """Определить, как поставщик поведёт себя на этом вызове (и уменьшить счётчик).
    Сначала — сбой, привязанный к этому заказу, потом — общие правила панели хаоса."""
    with Session.begin() as s:
        if order_ref:
            t = s.execute(
                select(TargetedRule).where(TargetedRule.order_ref == order_ref, TargetedRule.supplier == supplier,
                                           TargetedRule.op == op, TargetedRule.remaining > 0)
                .order_by(TargetedRule.id).limit(1).with_for_update()
            ).scalar_one_or_none()
            if t is not None:
                t.remaining -= 1
                return t.mode, 0
        c = s.execute(
            select(Chaos).where(Chaos.supplier == supplier, Chaos.op == op).with_for_update()
        ).scalar_one_or_none()
        if c is None or c.mode == "OK":
            return "OK", 0
        if c.remaining is not None and c.remaining <= 0:
            return "OK", 0
        if random.random() > c.probability:
            return "OK", 0
        mode = c.mode
        if mode == "CHAOS":
            mode = random.choice(CHAOS_POOL[op])
        if c.remaining is not None:
            c.remaining -= 1
        return mode, c.delay_ms


def log_req(supplier: str, op: str, mode: str, status: int, *, key: str | None = None,
            order_ref: str | None = None, booking_id: str | None = None, note: str = "") -> None:
    with Session.begin() as s:
        s.add(Req(supplier=supplier, op=op, idem_key=key, order_ref=order_ref,
                  booking_id=booking_id, mode=mode, http_status=status, note=note))


def check_supplier(supplier: str) -> None:
    if supplier not in SUPPLIERS:
        raise HTTPException(404, f"Неизвестный поставщик {supplier}")


def new_id(supplier: str) -> str:
    return PREFIX[supplier] + "-" + "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))


def as_dict(b: Booking) -> dict[str, Any]:
    return {
        "booking_id": b.id,
        "supplier": b.supplier,
        "idempotency_key": b.idem_key,
        "order_ref": b.order_ref,
        "step_ref": b.step_ref,
        "offer_id": b.offer_id,
        "title": b.title,
        "status": b.status,
        "amount": b.amount,
        "penalty": b.penalty,
        "charged": b.charged,
        "created_at": b.created_at.isoformat(),
        "updated_at": b.updated_at.isoformat(),
    }


def initial_status(supplier: str, body: dict) -> str:
    if supplier == "bank":
        return "HELD"              # деньги заблокированы на карте
    if supplier == "airline":
        return "HELD" if body.get("hold") else "ISSUED"
    return "CONFIRMED"


def create_booking(supplier: str, key: str, body: dict) -> tuple[Booking, bool]:
    """Создать бронь идемпотентно. Возвращает (бронь, создана_ли_сейчас)."""
    with Session.begin() as s:
        bid = new_id(supplier)
        stmt = pg_insert(Booking).values(
            id=bid, supplier=supplier, idem_key=key,
            order_ref=body.get("order_ref"), step_ref=body.get("step_ref"),
            offer_id=body.get("offer_id"), title=body.get("title", ""),
            status=initial_status(supplier, body), amount=int(body.get("amount") or body.get("price") or 0),
            payload=body, created_at=utcnow(), updated_at=utcnow(),
        ).on_conflict_do_nothing(constraint="uq_sim_supplier_idem").returning(Booking.id)
        created = s.execute(stmt).first() is not None
        b = s.execute(select(Booking).where(Booking.supplier == supplier, Booking.idem_key == key)).scalar_one()
        return b, created


def _late_create(supplier: str, key: str, body: dict) -> None:
    time.sleep(LATE_DELAY)
    b, created = create_booking(supplier, key, body)
    log_req(supplier, "book", "LATE_CONFIRM", 201 if created else 200, key=key,
            order_ref=body.get("order_ref"), booking_id=b.id,
            note="запоздалое подтверждение: бронь создана после таймаута" if created
            else "запоздалое подтверждение: бронь уже существовала")


# ---------------------------------------------------------------- бронирование

@app.post("/{supplier}/bookings", status_code=201)
def book(supplier: str, body: dict = Body(...), idempotency_key: str = Header(...)):
    check_supplier(supplier)
    order_ref = body.get("order_ref")
    mode, delay = take_mode(supplier, "book", order_ref)

    if mode == "ERROR_5XX":
        log_req(supplier, "book", mode, 503, key=idempotency_key, order_ref=order_ref, note="503, запрос не обработан")
        return JSONResponse({"error": "Service Unavailable"}, status_code=503)
    if mode == "TIMEOUT_NOT_BOOKED":
        log_req(supplier, "book", mode, 504, key=idempotency_key, order_ref=order_ref, note="завис, брони нет")
        time.sleep(TIMEOUT_SLEEP)
        return JSONResponse({"error": "Gateway Timeout"}, status_code=504)
    if mode == "LATE_CONFIRM":
        log_req(supplier, "book", mode, 504, key=idempotency_key, order_ref=order_ref,
                note=f"завис, бронь появится через {LATE_DELAY:.0f} с")
        threading.Thread(target=_late_create, args=(supplier, idempotency_key, body), daemon=True).start()
        time.sleep(TIMEOUT_SLEEP)
        return JSONResponse({"error": "Gateway Timeout"}, status_code=504)
    if mode == "SLOW":
        time.sleep((delay or random.randint(700, 1600)) / 1000)

    with Session() as s:
        existing = s.execute(
            select(Booking).where(Booking.supplier == supplier, Booking.idem_key == idempotency_key)
        ).scalar_one_or_none()

    if existing is None and mode == "REJECT":
        log_req(supplier, "book", mode, 409, key=idempotency_key, order_ref=order_ref, note="отказ: нет мест")
        return JSONResponse(
            {"reason": "NO_AVAILABILITY", "message": "Нет свободных мест на выбранные даты"}, status_code=409
        )

    b, created = create_booking(supplier, idempotency_key, body)
    status = 201 if created else 200
    log_req(supplier, "book", mode, status, key=idempotency_key, order_ref=order_ref, booking_id=b.id,
            note="бронь создана" if created else "повтор с тем же ключом: возвращена существующая бронь")

    if mode == "TIMEOUT_BUT_BOOKED":
        # Бронь уже создана, но ответ до клиента не дойдёт: самая коварная ситуация.
        time.sleep(TIMEOUT_SLEEP)
        return JSONResponse({"error": "Gateway Timeout"}, status_code=504)

    return JSONResponse({**as_dict(b), "replayed": not created}, status_code=status)


@app.get("/{supplier}/bookings")
def find_bookings(supplier: str, idempotency_key: str | None = None, order_ref: str | None = None):
    check_supplier(supplier)
    with Session() as s:
        if idempotency_key:
            b = s.execute(
                select(Booking).where(Booking.supplier == supplier, Booking.idem_key == idempotency_key)
            ).scalar_one_or_none()
            log_req(supplier, "status", "OK", 200 if b else 404, key=idempotency_key,
                    order_ref=b.order_ref if b else None, booking_id=b.id if b else None,
                    note="запрос статуса по ключу: найдено" if b else "запрос статуса по ключу: не найдено")
            if b is None:
                raise HTTPException(404, "Бронь с таким ключом не найдена")
            return as_dict(b)
        q = select(Booking).where(Booking.supplier == supplier)
        if order_ref:
            q = q.where(Booking.order_ref == order_ref)
        return [as_dict(b) for b in s.execute(q.order_by(Booking.created_at)).scalars()]


@app.get("/{supplier}/bookings/{booking_id}")
def get_booking(supplier: str, booking_id: str):
    check_supplier(supplier)
    with Session() as s:
        b = s.get(Booking, booking_id)
        if b is None or b.supplier != supplier:
            raise HTTPException(404, "Бронь не найдена")
        return as_dict(b)


class CancelBody(BaseModel):
    booking_key: str
    charge: int = 0
    reason: str = ""
    order_ref: str | None = None


@app.post("/{supplier}/bookings/cancel")
def cancel(supplier: str, body: CancelBody, idempotency_key: str = Header(...)):
    check_supplier(supplier)
    mode, delay = take_mode(supplier, "cancel", body.order_ref)
    if mode == "ERROR_5XX":
        log_req(supplier, "cancel", mode, 503, key=idempotency_key, note="отмена: 503")
        return JSONResponse({"error": "Service Unavailable"}, status_code=503)
    if mode == "TIMEOUT_NOT_BOOKED":
        log_req(supplier, "cancel", mode, 504, key=idempotency_key, note="отмена: завис")
        time.sleep(TIMEOUT_SLEEP)
        return JSONResponse({"error": "Gateway Timeout"}, status_code=504)
    if mode == "SLOW":
        time.sleep((delay or 800) / 1000)

    with Session.begin() as s:
        b = s.execute(
            select(Booking).where(Booking.supplier == supplier, Booking.idem_key == body.booking_key).with_for_update()
        ).scalar_one_or_none()
        if b is None:
            result = {"status": "NOT_FOUND", "already": True, "penalty": 0,
                      "message": "Брони с таким ключом нет: отменять нечего"}
            note, bid, oref = "отмена: брони нет (идемпотентный no-op)", None, None
        elif b.status in ("CANCELLED", "RELEASED"):
            result = {**as_dict(b), "already": True}
            note, bid, oref = "отмена: уже отменена ранее", b.id, b.order_ref
        else:
            if supplier == "bank":
                b.status = "RELEASED"
                b.charged = max(0, min(body.charge, b.amount))
            else:
                if supplier == "airline" and b.status == "ISSUED":
                    b.penalty = round(b.amount * 0.3)   # выписанный билет возвращается со штрафом
                b.status = "CANCELLED"
            b.updated_at = utcnow()
            result = {**as_dict(b), "already": False}
            note, bid, oref = "отмена выполнена", b.id, b.order_ref
    log_req(supplier, "cancel", mode, 200, key=idempotency_key, order_ref=oref, booking_id=bid, note=note)

    if mode == "TIMEOUT_BUT_BOOKED":
        time.sleep(TIMEOUT_SLEEP)
        return JSONResponse({"error": "Gateway Timeout"}, status_code=504)
    return result


@app.post("/{supplier}/bookings/{booking_id}/{action}")
def booking_action(supplier: str, booking_id: str, action: str, body: dict = Body(default={}),
                   idempotency_key: str = Header(...)):
    check_supplier(supplier)
    target = {("airline", "issue"): "ISSUED", ("bank", "capture"): "CAPTURED"}.get((supplier, action))
    if target is None:
        raise HTTPException(404, "Неизвестное действие")
    mode, delay = take_mode(supplier, "action")
    if mode == "ERROR_5XX":
        log_req(supplier, action, mode, 503, key=idempotency_key, booking_id=booking_id, note=f"{action}: 503")
        return JSONResponse({"error": "Service Unavailable"}, status_code=503)
    if mode == "TIMEOUT_NOT_BOOKED":
        log_req(supplier, action, mode, 504, key=idempotency_key, booking_id=booking_id, note=f"{action}: завис")
        time.sleep(TIMEOUT_SLEEP)
        return JSONResponse({"error": "Gateway Timeout"}, status_code=504)
    if mode == "SLOW":
        time.sleep((delay or 800) / 1000)

    with Session.begin() as s:
        b = s.get(Booking, booking_id, with_for_update=True)
        if b is None or b.supplier != supplier:
            raise HTTPException(404, "Бронь не найдена")
        oref = b.order_ref
        if b.status == target:
            result, code, note = {**as_dict(b), "already": True}, 200, f"{action}: уже выполнено (повтор)"
        elif mode == "REJECT" or b.status in ("CANCELLED", "RELEASED"):
            result = {"reason": "INVALID_STATE", "message": f"Нельзя выполнить {action} в статусе {b.status}"}
            code, note = 409, f"{action}: отказ"
        elif action == "capture":
            amount = int(body.get("amount", b.amount))
            if amount > b.amount:
                result = {"reason": "AMOUNT_EXCEEDS_HOLD", "message": "Сумма больше заблокированной"}
                code, note = 409, "capture: сумма больше холда"
            else:
                b.status, b.charged, b.updated_at = "CAPTURED", amount, utcnow()
                result, code, note = {**as_dict(b), "already": False}, 200, f"списано {amount} ₽"
        else:
            b.status, b.updated_at = target, utcnow()
            result, code, note = {**as_dict(b), "already": False}, 200, "билет выписан"
    log_req(supplier, action, mode, code, key=idempotency_key, order_ref=oref, booking_id=booking_id, note=note)

    if mode == "TIMEOUT_BUT_BOOKED" and code == 200:
        time.sleep(TIMEOUT_SLEEP)
        return JSONResponse({"error": "Gateway Timeout"}, status_code=504)
    return JSONResponse(result, status_code=code)


# ---------------------------------------------------------------- инвентарь

@app.get("/catalog/search")
def catalog_search(frm: str = Query(..., alias="from"), to: str = Query(...), date_from: str = Query(...),
                   date_to: str = Query(...), travelers: int = 1):
    return inventory.search(frm, to, date_from, date_to, travelers)


@app.get("/catalog/cities")
def catalog_cities():
    return [{"code": k, "name": v} for k, v in inventory.CITIES.items()]


@app.get("/hotel/alternatives")
def hotel_alternatives(city: str, date_from: str, date_to: str, travelers: int = 1,
                       exclude: str = "", max_price: int | None = None, order_ref: str | None = None):
    mode, _ = take_mode("hotel", "alternatives", order_ref)
    if mode == "NO_ALTERNATIVES":
        log_req("hotel", "alternatives", mode, 200, note="вариантов замены нет")
        return []
    items = [h for h in inventory.hotels(city, date_from, date_to, travelers) if h["id"] not in exclude.split(",")]
    if max_price is not None:
        items = [h for h in items if h["price"] <= max_price]
    items.sort(key=lambda h: (-h["rating"], h["price"]))
    log_req("hotel", "alternatives", mode, 200, note=f"найдено вариантов: {len(items)}")
    return items


# ---------------------------------------------------------------- панель хаоса и бухгалтерия

class ChaosBody(BaseModel):
    mode: str = "OK"
    remaining: int | None = None
    probability: float = 1.0
    delay_ms: int = 0


def set_chaos(s, supplier: str, op: str, mode: str, remaining: int | None = None,
              probability: float = 1.0, delay_ms: int = 0) -> None:
    c = s.get(Chaos, (supplier, op))
    if c is None:
        c = Chaos(supplier=supplier, op=op)
        s.add(c)
    c.mode, c.remaining, c.probability, c.delay_ms = mode, remaining, probability, delay_ms


PRESETS: dict[str, dict] = {
    "normal": {"title": "Всё работает", "desc": "Поставщики отвечают за 0,5–1 с, шаги загораются по очереди"},
    "hotel_reject": {"title": "Отель отказал", "desc": "Гостиница отвечает «нет мест» один раз, есть варианты замены"},
    "hotel_reject_no_alt": {"title": "Отель отказал, замены нет", "desc": "Отказ гостиницы и пустой список альтернатив: откат всей поездки"},
    "airline_timeout_booked": {"title": "Таймаут авиа (бронь создана)", "desc": "Авиакомпания создаёт бронь, но ответ теряется: проверка статуса вместо дубля"},
    "hotel_timeout_not_booked": {"title": "Таймаут отеля (брони нет)", "desc": "Гостиница зависает, бронь не создана: безопасный повтор тем же ключом"},
    "cancel_flaky": {"title": "Отмена авиа сбоит 2 раза", "desc": "Отель отказал без замены, отмена билета дважды падает с 503 и проходит с третьей попытки"},
    "cancel_fail_forever": {"title": "Отмена авиа не проходит", "desc": "Компенсация невозможна: заказ уходит на ручной разбор оператору"},
    "chaos_30": {"title": "Хаос 30%", "desc": "Каждый вызов любого поставщика с вероятностью 30% сбоит случайным образом"},
}


def apply_preset(name: str) -> None:
    if name not in PRESETS:
        raise HTTPException(404, "Нет такого пресета")
    with Session.begin() as s:
        for sup in SUPPLIERS:
            for op in OPS:
                if op == "book":
                    set_chaos(s, sup, op, "SLOW", None, 1.0, 600 if sup != "bank" else 400)
                else:
                    set_chaos(s, sup, op, "OK")
        if name == "hotel_reject":
            set_chaos(s, "hotel", "book", "REJECT", 1)
        elif name == "hotel_reject_no_alt":
            set_chaos(s, "hotel", "book", "REJECT", 1)
            set_chaos(s, "hotel", "alternatives", "NO_ALTERNATIVES", 1)
        elif name == "airline_timeout_booked":
            set_chaos(s, "airline", "book", "TIMEOUT_BUT_BOOKED", 1)
        elif name == "hotel_timeout_not_booked":
            set_chaos(s, "hotel", "book", "TIMEOUT_NOT_BOOKED", 1)
        elif name == "cancel_flaky":
            set_chaos(s, "hotel", "book", "REJECT", 1)
            set_chaos(s, "hotel", "alternatives", "NO_ALTERNATIVES", 1)
            set_chaos(s, "airline", "cancel", "ERROR_5XX", 2)
        elif name == "cancel_fail_forever":
            set_chaos(s, "hotel", "book", "REJECT", 1)
            set_chaos(s, "hotel", "alternatives", "NO_ALTERNATIVES", 1)
            set_chaos(s, "airline", "cancel", "ERROR_5XX", None)
        elif name == "chaos_30":
            for sup in SUPPLIERS:
                for op in ("book", "cancel", "action"):
                    set_chaos(s, sup, op, "CHAOS", None, 0.3)


@app.get("/sim/meta")
def sim_meta():
    return {
        "suppliers": [{"code": k, "name": SUPPLIER_NAMES[k]} for k in SUPPLIERS],
        "ops": OPS,
        "modes": [{"code": k, "name": v} for k, v in MODES.items()],
        "presets": [{"code": k, **v} for k, v in PRESETS.items()],
    }


@app.get("/sim/chaos")
def get_chaos():
    with Session() as s:
        rows = s.execute(select(Chaos)).scalars().all()
        return [
            {"supplier": c.supplier, "op": c.op, "mode": c.mode, "remaining": c.remaining,
             "probability": c.probability, "delay_ms": c.delay_ms}
            for c in rows
        ]


@app.put("/sim/chaos/{supplier}/{op}")
def put_chaos(supplier: str, op: str, body: ChaosBody):
    check_supplier(supplier)
    if op not in OPS or body.mode not in MODES:
        raise HTTPException(422, "Неверная операция или режим")
    with Session.begin() as s:
        set_chaos(s, supplier, op, body.mode, body.remaining, body.probability, body.delay_ms)
    return {"ok": True}


@app.post("/sim/chaos/preset/{name}")
def post_preset(name: str):
    apply_preset(name)
    return {"ok": True, "preset": name}


@app.get("/sim/ledger")
def ledger(order_ref: str | None = None, limit: int = 300):
    with Session() as s:
        qb = select(Booking)
        qr = select(Req)
        if order_ref:
            qb = qb.where(Booking.order_ref == order_ref)
            qr = qr.where(Req.order_ref == order_ref)
        bookings = s.execute(qb.order_by(Booking.created_at.desc()).limit(limit)).scalars().all()
        reqs = s.execute(qr.order_by(Req.id.desc()).limit(limit)).scalars().all()
        summary: dict[str, dict] = {}
        for sup in SUPPLIERS:
            summary[sup] = {"requests": 0, "book_requests": 0, "bookings": 0, "active": 0}
        for r in reqs:
            summary[r.supplier]["requests"] += 1
            if r.op == "book":
                summary[r.supplier]["book_requests"] += 1
        for b in bookings:
            summary[b.supplier]["bookings"] += 1
            if b.status in ACTIVE_STATUSES:
                summary[b.supplier]["active"] += 1
        return {
            "bookings": [as_dict(b) for b in bookings],
            "requests": [
                {"id": r.id, "supplier": r.supplier, "op": r.op, "idempotency_key": r.idem_key,
                 "order_ref": r.order_ref, "booking_id": r.booking_id, "mode": r.mode,
                 "http_status": r.http_status, "note": r.note, "created_at": r.created_at.isoformat()}
                for r in reqs
            ],
            "summary": summary,
        }


class TargetedIn(BaseModel):
    order_ref: str
    rules: list[dict]


@app.post("/sim/targeted")
def add_targeted(body: TargetedIn):
    """Сбои для одного заказа: [{supplier, op, mode, remaining}]. Сработают только на нём."""
    with Session.begin() as s:
        for r in body.rules:
            check_supplier(r["supplier"])
            s.add(TargetedRule(order_ref=body.order_ref, supplier=r["supplier"], op=r["op"], mode=r["mode"],
                               remaining=int(r.get("remaining", 1))))
    return {"ok": True}


class RefsIn(BaseModel):
    order_refs: list[str]


@app.post("/sim/active-bookings")
def active_bookings(body: RefsIn):
    """Действующие брони по списку заказов — одним запросом (для сверки оркестратора)."""
    if not body.order_refs:
        return []
    with Session() as s:
        q = select(Booking).where(Booking.order_ref.in_(body.order_refs),
                                  Booking.status.in_(["CONFIRMED", "HELD", "ISSUED"]))
        return [as_dict(b) for b in s.execute(q).scalars()]


@app.get("/sim/all-bookings")
def all_bookings():
    with Session() as s:
        return [as_dict(b) for b in s.execute(select(Booking)).scalars()]


@app.post("/sim/reset")
def reset():
    with Session.begin() as s:
        s.execute(delete(Booking))
        s.execute(delete(Req))
        s.execute(delete(TargetedRule))
    apply_preset("normal")
    return {"ok": True}


@app.get("/health")
def health():
    return {"ok": True}
