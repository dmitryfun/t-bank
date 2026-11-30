"""HTTP API оркестратора (клиентское приложение, оператор, демо-инструменты).

Запуск: uvicorn app.api:app --port 8000
API только принимает заказы и решения; всю работу с поставщиками делает воркер.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import random
import threading
import time
import uuid
from collections import Counter, defaultdict
from typing import Literal

import hmac
import os

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError

from . import auditor, fsm, live, suppliers
from .db import HOLD_RESERVE, ORDER_DEADLINE_SECONDS, SIM_URL, SessionLocal, init_db, utcnow
from .fsm import LABELS, STEP_CLIENT, SUPPLIER, log
from .models import DemoFlag, Event, Order, OrderAudit, Step, WorkerHeartbeat

app = FastAPI(
    title="Т-Путешествия · оркестратор составного бронирования",
    description="Saga-оркестратор: независимые поставщики, идемпотентность, компенсации, восстановление после падения.",
    version="1.0",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
                   expose_headers=["Idempotent-Replayed"])



# ------------------------------------------------------------------ защита разрушающих демо-ручек
#
# На публичном стенде задан ADMIN_TOKEN: сбросить данные или запустить хаос-прогон на сотни заказов
# может только тот, кто знает токен (заголовок X-Admin-Token). Локально переменная пустая — защиты нет.

ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "").strip()


def require_admin(x_admin_token: str | None = Header(None)) -> None:
    if ADMIN_TOKEN and not hmac.compare_digest((x_admin_token or "").strip().encode(), ADMIN_TOKEN.encode()):
        raise HTTPException(403, "Нужен вход администратора стенда")


ADMIN = [Depends(require_admin)]

@app.on_event("startup")
def _startup() -> None:
    init_db()


@app.on_event("startup")
async def _start_live() -> None:
    import asyncio
    asyncio.get_running_loop().create_task(live.listen_forever())


@app.websocket("/api/ws")
async def ws_endpoint(ws: WebSocket, order: str | None = None):
    """Живой поток: ?order=<id> — события одного заказа, без параметра — вся система."""
    await live.serve(ws, order)


# ------------------------------------------------------------------ схемы

class TripIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    from_: str = Field(alias="from")
    to: str
    date_from: str
    date_to: str
    travelers: int = Field(1, ge=1, le=6)


class OrderIn(BaseModel):
    trip: TripIn
    flight_id: str
    hotel_id: str
    transfer_id: str | None = None
    insurance_id: str | None = None
    strategy: Literal["HOLD_THEN_CONFIRM", "SEQUENTIAL"] = "HOLD_THEN_CONFIRM"
    replacement_policy: Literal["ASK", "AUTO", "NONE"] = "ASK"


class DecisionIn(BaseModel):
    accept: bool


class CrashIn(BaseModel):
    step_type: Literal["PAYMENT", "FLIGHT", "HOTEL", "TRANSFER", "INSURANCE", "TICKET_ISSUE", "CAPTURE"]


class ChaosRunIn(BaseModel):
    n: int = Field(30, ge=1, le=1000)
    probability: float = Field(0.3, ge=0, le=1)
    crash_every_s: int = Field(20, ge=0, le=600)


# ------------------------------------------------------------------ сериализация

def step_dict(st: Step) -> dict:
    return {
        "id": str(st.id), "type": st.type, "label": LABELS[st.type], "revision": st.revision, "seq": st.seq,
        "critical": st.critical, "status": st.status, "price": st.price, "title": st.title,
        "supplier": SUPPLIER[st.type], "supplier_ref": st.supplier_ref, "attempts": st.attempts,
        "comp_attempts": st.comp_attempts, "last_error": st.last_error, "penalty": st.penalty,
        "abandoned": st.abandoned, "resolved_by_lookup": st.resolved_by_lookup, "locked_by": st.locked_by,
        "updated_at": st.updated_at.isoformat() if st.updated_at else None,
        "client_status": ("Не удалось, деньги не списаны" if st.status == "FAILED" and not st.critical
                          else STEP_CLIENT.get(st.status, st.status)),
        "params": st.params,
    }


def order_dict(o: Order, steps: list[Step] | None = None) -> dict:
    steps = steps if steps is not None else o.steps
    return {
        "id": str(o.id), "status": o.status, "client_status": fsm.client_status(o),
        "strategy": o.strategy, "replacement_policy": o.replacement_policy, "trip": o.trip,
        "total_amount": o.total_amount, "hold_amount": o.hold_amount, "captured_amount": o.captured_amount,
        "penalty_amount": o.penalty_amount, "failure_reason": o.failure_reason, "offer": o.offer,
        "decision_deadline_at": o.decision_deadline_at.isoformat() if o.decision_deadline_at else None,
        "idempotency_key": o.idempotency_key,
        "created_at": o.created_at.isoformat(), "updated_at": o.updated_at.isoformat() if o.updated_at else None,
        "finished_at": o.finished_at.isoformat() if o.finished_at else None,
        "steps": [step_dict(x) for x in sorted(steps, key=lambda x: (x.seq, x.revision))],
    }


def event_dict(e: Event) -> dict:
    return {
        "id": e.id, "order_id": str(e.order_id) if e.order_id else None,
        "step_id": str(e.step_id) if e.step_id else None, "step_type": e.step_type, "type": e.type,
        "level": e.level, "message": e.message, "actor": e.actor, "payload": e.payload,
        "created_at": e.created_at.isoformat(),
    }


def parse_uuid(x: str) -> uuid.UUID:
    try:
        return uuid.UUID(x)
    except ValueError:
        raise HTTPException(404, "Заказ не найден") from None


# ------------------------------------------------------------------ каталог

@app.get("/api/catalog/cities")
def cities():
    return suppliers.cities()


@app.get("/api/catalog/search")
def search_offers(frm: str = Query(..., alias="from"), to: str = Query(...), date_from: str = Query(...),
                  date_to: str = Query(...), travelers: int = 1):
    if date_to <= date_from:
        raise HTTPException(422, "Дата возвращения должна быть позже даты вылета")
    try:
        return suppliers.search({"from": frm, "to": to, "date_from": date_from, "date_to": date_to,
                                 "travelers": travelers})
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Каталог поставщиков недоступен: {e}") from e


# ------------------------------------------------------------------ заказы

def request_hash(body: OrderIn) -> str:
    raw = json.dumps(body.model_dump(by_alias=True), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def _replay(order_id, h: str) -> dict:
    with SessionLocal.begin() as s:
        o = s.get(Order, order_id)
        if o.request_hash != h:
            raise HTTPException(422, "Idempotency-Key уже использован с другим содержимым заказа")
        log(s, o.id, "IDEMPOTENT_REPLAY",
            "↺ Повторный запрос с тем же Idempotency-Key: возвращён существующий заказ, новый НЕ создан",
            level="info")
        return {"order_id": str(o.id), "status": o.status, "replayed": True}


def create_order_core(body: OrderIn, key: str, scenario: str | None = None) -> tuple[dict, bool]:
    if not key or len(key) > 200:
        raise HTTPException(400, "Нужен заголовок Idempotency-Key")
    h = request_hash(body)
    with SessionLocal() as s:
        existing = s.scalar(select(Order.id).where(Order.idempotency_key == key))
    if existing:
        return _replay(existing, h), True

    t = body.trip
    try:
        cat = suppliers.search({"from": t.from_, "to": t.to, "date_from": t.date_from, "date_to": t.date_to,
                                "travelers": t.travelers})
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Каталог поставщиков недоступен: {e}") from e

    def pick(kind: str, oid: str | None):
        if oid is None:
            return None
        item = next((x for x in cat[kind] if x["id"] == oid), None)
        if item is None:
            raise HTTPException(422, f"Предложение {oid} не найдено")
        return item

    flight, hotel = pick("flights", body.flight_id), pick("hotels", body.hotel_id)
    transfer, insurance = pick("transfers", body.transfer_id), pick("insurances", body.insurance_id)
    items = [x for x in (flight, hotel, transfer, insurance) if x]
    total = sum(int(x["price"]) for x in items)
    hold = int(math.ceil(total * (1 + HOLD_RESERVE) / 100) * 100)
    names = {c: n for c, n in ((c["code"], c["name"]) for c in suppliers.cities())}

    oid = uuid.uuid4()
    sc = _attach_scenario(oid, scenario) if scenario else None
    try:
        with SessionLocal.begin() as s:
            o = Order(
                id=oid, idempotency_key=key, request_hash=h, status="PROCESSING", strategy=body.strategy,
                replacement_policy=body.replacement_policy,
                trip={"from": t.from_, "to": t.to, "from_name": names.get(t.from_, t.from_),
                      "to_name": names.get(t.to, t.to), "date_from": t.date_from, "date_to": t.date_to,
                      "travelers": t.travelers},
                total_amount=total, hold_amount=hold, penalty_amount=0,
                deadline_at=utcnow() + dt.timedelta(seconds=ORDER_DEADLINE_SECONDS),
            )
            s.add(o)
            s.flush()
            steps = [fsm.make_step(o, "PAYMENT", status="PENDING", price=hold, title=f"Блокировка {fsm.rub(hold)}")]
            steps.append(fsm.make_step(o, "FLIGHT", params=flight, price=flight["price"], title=flight["title"]))
            steps.append(fsm.make_step(o, "HOTEL", params=hotel, price=hotel["price"], title=hotel["title"]))
            if transfer:
                steps.append(fsm.make_step(o, "TRANSFER", params=transfer, price=transfer["price"],
                                           title=transfer["title"], critical=False))
            if insurance:
                steps.append(fsm.make_step(o, "INSURANCE", params=insurance, price=insurance["price"],
                                           title=insurance["title"], critical=False))
            if body.strategy == "HOLD_THEN_CONFIRM":
                steps.append(fsm.make_step(o, "TICKET_ISSUE", title="Выписка билета"))
            steps.append(fsm.make_step(o, "CAPTURE", title="Списание фактической стоимости"))
            s.add_all(steps)
            mode = ("резерв мест, выписка билета в конце" if body.strategy == "HOLD_THEN_CONFIRM"
                    else "билет выписывается сразу")
            log(s, o.id, "ORDER_CREATED",
                f"Заказ создан: {o.trip['from_name']} → {o.trip['to_name']}, {len(items)} компонента, "
                f"{fsm.rub(total)}. Режим: {mode}. Idempotency-Key …{key[-12:]}", level="info")
            if sc:
                log(s, o.id, "SCENARIO_ATTACHED", f"🧪 Для жюри: на этом заказе сработает сбой «{sc['title']}»",
                    level="info", payload={"scenario": sc["code"]})
    except IntegrityError:
        # Гонка двух одновременных запросов с одним ключом: второй читает созданный первым заказ.
        with SessionLocal() as s:
            existing = s.scalar(select(Order.id).where(Order.idempotency_key == key))
        return _replay(existing, h), True
    return {"order_id": str(oid), "status": "PROCESSING", "replayed": False}, False


@app.post("/api/orders", status_code=202)
def create_order(body: OrderIn, response: Response, idempotency_key: str = Header(..., alias="Idempotency-Key"),
                 x_demo_scenario: str | None = Header(None)):
    scenario = x_demo_scenario if x_demo_scenario and x_demo_scenario != "happy" else None
    if scenario and scenario not in CLIENT_SCENARIOS:
        raise HTTPException(422, "Нет такого сценария")
    data, replayed = create_order_core(body, idempotency_key, scenario)
    if replayed:
        response.status_code = 200
        response.headers["Idempotent-Replayed"] = "true"
    return data


@app.get("/api/orders")
def list_orders(limit: int = 30, status: str | None = None):
    with SessionLocal() as s:
        q = select(Order).order_by(Order.created_at.desc()).limit(min(limit, 500))
        if status:
            q = q.where(Order.status == status)
        return [order_dict(o) for o in s.scalars(q)]


@app.get("/api/orders/{order_id}")
def get_order(order_id: str):
    with SessionLocal() as s:
        o = s.get(Order, parse_uuid(order_id))
        if o is None:
            raise HTTPException(404, "Заказ не найден")
        return order_dict(o)


@app.get("/api/orders/{order_id}/events")
def order_events(order_id: str, after: int = 0):
    with SessionLocal() as s:
        q = (select(Event).where(Event.order_id == parse_uuid(order_id), Event.id > after)
             .order_by(Event.id).limit(1000))
        return [event_dict(e) for e in s.scalars(q)]


@app.get("/api/events")
def all_events(after: int = 0, limit: int = 200):
    with SessionLocal() as s:
        if after:
            q = select(Event).where(Event.id > after).order_by(Event.id).limit(limit)
            return [event_dict(e) for e in s.scalars(q)]
        q = select(Event).order_by(Event.id.desc()).limit(limit)
        return [event_dict(e) for e in reversed(list(s.scalars(q)))]


@app.post("/api/orders/{order_id}/decision")
def decision(order_id: str, body: DecisionIn):
    with SessionLocal.begin() as s:
        oid = parse_uuid(order_id)
        if s.get(Order, oid) is None:
            raise HTTPException(404, "Заказ не найден")
        o = fsm.lock_order(s, oid)
        if o.status != "AWAITING_CUSTOMER":
            raise HTTPException(409, "Решение уже не требуется")
        steps = fsm.load_steps(s, oid)
        if body.accept:
            failed = next(x for x in fsm.active_steps(steps) if x.type == "HOTEL")
            log(s, o.id, "CUSTOMER_DECISION", "Клиент согласился на замену гостиницы", level="info")
            fsm.create_replacement(s, o, failed, auto=False)
        else:
            log(s, o.id, "CUSTOMER_DECISION", "Клиент отказался от замены", level="info")
            fsm.start_compensation(s, o, steps, "Клиент отказался от замены гостиницы")
        return order_dict(o, fsm.load_steps(s, oid))


@app.post("/api/orders/{order_id}/cancel")
def cancel_order(order_id: str):
    with SessionLocal.begin() as s:
        oid = parse_uuid(order_id)
        if s.get(Order, oid) is None:
            raise HTTPException(404, "Заказ не найден")
        o = fsm.lock_order(s, oid)
        if o.status not in ("PROCESSING", "AWAITING_CUSTOMER"):
            raise HTTPException(409, "Заказ уже нельзя отменить этим способом")
        steps = fsm.load_steps(s, oid)
        log(s, o.id, "CUSTOMER_CANCEL", "Клиент отменил заказ", level="info")
        fsm.start_compensation(s, o, steps, "Отменено клиентом")
        return order_dict(o, fsm.load_steps(s, oid))


# ------------------------------------------------------------------ оператор

@app.get("/api/ops/attention")
def attention():
    with SessionLocal() as s:
        q = select(Order).where(Order.status == "REQUIRES_ATTENTION").order_by(Order.created_at.desc())
        return [order_dict(o) for o in s.scalars(q)]


def _ops_step(step_id: str):
    s = SessionLocal()
    s.begin()
    oid = s.scalar(select(Step.order_id).where(Step.id == parse_uuid(step_id)))
    if oid is None:
        s.rollback()
        s.close()
        raise HTTPException(404, "Шаг не найден")
    o = fsm.lock_order(s, oid)
    steps = fsm.load_steps(s, oid)
    st = next(x for x in steps if str(x.id) == step_id)
    if st.status != "COMPENSATION_FAILED":
        s.rollback()
        s.close()
        raise HTTPException(409, "Шаг не требует ручного разбора")
    return s, o, st, steps


@app.post("/api/ops/steps/{step_id}/retry-cancel", dependencies=ADMIN)
def ops_retry(step_id: str):
    s, o, st, _ = _ops_step(step_id)
    with s:
        fsm.move_step(s, st, "COMPENSATING")
        st.comp_attempts = 0
        st.next_attempt_at = utcnow()
        if o.status == "REQUIRES_ATTENTION":
            fsm.move_order(s, o, "COMPENSATING")
        log(s, o.id, "OPS_RETRY", f"👤 Оператор: повторить отмену «{LABELS[st.type]}»", level="info", step=st)
        s.commit()
    return {"ok": True}


@app.post("/api/ops/steps/{step_id}/mark-resolved", dependencies=ADMIN)
def ops_resolved(step_id: str):
    s, o, st, steps = _ops_step(step_id)
    with s:
        fsm.move_step(s, st, "COMPENSATED")
        log(s, o.id, "OPS_RESOLVED",
            f"👤 Оператор: «{LABELS[st.type]}» отменено вручную у поставщика", level="info", step=st)
        if o.status == "REQUIRES_ATTENTION":
            fsm.move_order(s, o, "COMPENSATING")
            fsm.compensate_next(s, o, steps)
        s.commit()
    return {"ok": True}


# ------------------------------------------------------------------ система и демо

@app.get("/api/system/workers")
def workers():
    with SessionLocal() as s:
        rows = s.scalars(select(WorkerHeartbeat).where(
            WorkerHeartbeat.last_seen > utcnow() - dt.timedelta(minutes=3)).order_by(WorkerHeartbeat.started_at))
        now = utcnow()
        return [{
            "worker_id": w.worker_id, "started_at": w.started_at.isoformat(), "last_seen": w.last_seen.isoformat(),
            "alive": (now - w.last_seen).total_seconds() < 4, "steps_done": w.steps_done,
        } for w in rows]


@app.get("/api/demo/crash")
def get_crash():
    with SessionLocal() as s:
        f = s.get(DemoFlag, "crash_at")
        return {"step_type": f.value if f else None}


@app.post("/api/demo/crash", dependencies=ADMIN)
def set_crash(body: CrashIn):
    with SessionLocal.begin() as s:
        s.merge(DemoFlag(key="crash_at", value=body.step_type))
        log(s, None, "CRASH_ARMED", f"💣 Демо: воркер упадёт после ответа поставщика на шаге «{LABELS[body.step_type]}»",
            level="warning")
    return {"step_type": body.step_type}


@app.delete("/api/demo/crash", dependencies=ADMIN)
def clear_crash():
    with SessionLocal.begin() as s:
        s.execute(delete(DemoFlag).where(DemoFlag.key == "crash_at"))
    return {"step_type": None}


@app.post("/api/demo/reset", dependencies=ADMIN)
def reset():
    if CHAOS_STATE.get("running"):
        raise HTTPException(409, "Идёт хаос-прогон")
    if AUTOPILOT.get("running"):
        raise HTTPException(409, "Сначала остановите автопилот")
    with SessionLocal.begin() as s:
        s.execute(delete(OrderAudit))
        s.execute(delete(Event))
        s.execute(delete(Step))
        s.execute(delete(Order))
        s.execute(delete(DemoFlag))
    suppliers.sim_post("/sim/reset")
    return {"ok": True}


# ------------------------------------------------------------------ метрики и инварианты

ACTIVE = {"CONFIRMED", "HELD", "ISSUED", "CAPTURED"}
SUP_OF = {"FLIGHT": "airline", "HOTEL": "hotel", "TRANSFER": "transfer", "INSURANCE": "insurance"}


@app.get("/api/stats")
def stats():
    with SessionLocal() as s:
        orders = list(s.scalars(select(Order)))
        by_status = Counter(o.status for o in orders)
        unknown_resolved = s.scalar(select(func.count()).select_from(Event).where(Event.type == "STATUS_RESOLVED"))
        takeovers = s.scalar(select(func.count()).select_from(Event).where(Event.type == "WORKER_TAKEOVER"))
        replays = s.scalar(select(func.count()).select_from(Event).where(Event.type == "IDEMPOTENT_REPLAY"))
        crashes = s.scalar(select(func.count()).select_from(Event).where(Event.type == "WORKER_CRASHED"))
        conf = [(o.finished_at - o.created_at).total_seconds() for o in orders
                if o.status == "CONFIRMED" and o.finished_at]
        try:
            bookings = suppliers.all_bookings()
            ledger = suppliers.ledger()
        except httpx.HTTPError:
            bookings, ledger = [], {"summary": {}}
        by_order: dict[str, list[dict]] = defaultdict(list)
        for b in bookings:
            by_order[b["order_ref"]].append(b)

        violations, duplicates, orphans, checked = [], 0, 0, 0
        known = {str(o.id) for o in orders}
        for o in orders:
            if o.status not in ("CONFIRMED", "CANCELLED"):
                continue
            checked += 1
            mine = by_order.get(str(o.id), [])
            act = fsm.active_steps(o.steps)
            for stype, sup in SUP_OF.items():
                active_b = [b for b in mine if b["supplier"] == sup and b["status"] in ACTIVE]
                expected = 0
                if o.status == "CONFIRMED":
                    expected = sum(1 for x in act if x.type == stype and x.status == "CONFIRMED")
                if len(active_b) > expected:
                    if o.status == "CONFIRMED":
                        duplicates += len(active_b) - expected
                        violations.append({"order_id": str(o.id), "message": f"{LABELS[stype]}: лишних активных броней {len(active_b) - expected}"})
                    else:
                        orphans += len(active_b)
                        violations.append({"order_id": str(o.id), "message": f"{LABELS[stype]}: активная бронь у отменённого заказа"})
                elif len(active_b) < expected:
                    violations.append({"order_id": str(o.id), "message": f"{LABELS[stype]}: подтверждено у нас, но нет брони у поставщика"})
            pays = [b for b in mine if b["supplier"] == "bank"]
            if len(pays) > 1:
                duplicates += len(pays) - 1
                violations.append({"order_id": str(o.id), "message": "Банк: больше одной блокировки"})
            if o.status == "CONFIRMED" and pays and (pays[0]["status"] != "CAPTURED" or pays[0]["charged"] != o.captured_amount):
                violations.append({"order_id": str(o.id), "message": "Банк: списание не совпадает с заказом"})
            if o.status == "CANCELLED" and pays and pays[0]["status"] != "RELEASED":
                violations.append({"order_id": str(o.id), "message": "Банк: блокировка не снята"})
        for ref, bs in by_order.items():
            if ref not in known and any(b["status"] in ACTIVE for b in bs):
                orphans += 1
                violations.append({"order_id": ref, "message": "Бронь у поставщика без заказа"})
        return {
            "total": len(orders),
            "orders_by_status": dict(by_status),
            "invariants": {"checked": checked, "ok": not violations, "violations": violations[:50],
                           "duplicates": duplicates, "orphans": orphans},
            "unknown_resolved": unknown_resolved, "takeovers": takeovers, "idempotent_replays": replays,
            "crashes": crashes,
            "avg_confirm_seconds": round(sum(conf) / len(conf), 1) if conf else None,
            "supplier_summary": ledger.get("summary", {}),
        }


# ------------------------------------------------------------------ хаос-прогон

CHAOS_STATE: dict = {"running": False}


def _chaos_run(n: int, p: float, crash_every: int) -> None:
    sim = httpx.Client(base_url=SIM_URL, timeout=10)
    try:
        sim.post("/sim/chaos/preset/normal")
        for sup in ("airline", "hotel", "transfer", "insurance", "bank"):
            for op in ("book", "cancel", "action"):
                sim.put(f"/sim/chaos/{sup}/{op}", json={"mode": "CHAOS", "probability": p})
        sim.put("/sim/chaos/hotel/book", json={"mode": "CHAOS", "probability": p})
        start = dt.date.today() + dt.timedelta(days=20)
        routes = [("OMS", "AER"), ("OMS", "MOW"), ("OMS", "LED"), ("OMS", "KZN"), ("MOW", "KGD")]
        ids: list[str] = []
        last_crash = time.monotonic()
        for i in range(n):
            frm, to = random.choice(routes)
            d1 = start + dt.timedelta(days=random.randint(0, 30))
            d2 = d1 + dt.timedelta(days=random.randint(3, 10))
            cat = suppliers.search({"from": frm, "to": to, "date_from": d1.isoformat(), "date_to": d2.isoformat(),
                                    "travelers": random.randint(1, 3)})
            body = OrderIn(
                trip=TripIn(**{"from": frm, "to": to, "date_from": d1.isoformat(), "date_to": d2.isoformat(),
                               "travelers": 1}),
                flight_id=random.choice(cat["flights"])["id"], hotel_id=random.choice(cat["hotels"])["id"],
                transfer_id=random.choice([None] + [x["id"] for x in cat["transfers"]]),
                insurance_id=random.choice([None] + [x["id"] for x in cat["insurances"]]),
                strategy=random.choice(["HOLD_THEN_CONFIRM", "SEQUENTIAL"]),
                replacement_policy=random.choice(["AUTO", "NONE"]),
            )
            key = f"chaos-{uuid.uuid4()}"
            data, _ = create_order_core(body, key)
            if random.random() < 0.3:      # имитируем двойной клик
                create_order_core(body, key)
            ids.append(data["order_id"])
            CHAOS_STATE["created"] = len(ids)
            if crash_every and time.monotonic() - last_crash > crash_every:
                last_crash = time.monotonic()
                set_crash(CrashIn(step_type=random.choice(["FLIGHT", "HOTEL", "TRANSFER", "INSURANCE", "PAYMENT"])))
            time.sleep(0.3)
        deadline = time.monotonic() + 1800
        while time.monotonic() < deadline:
            with SessionLocal() as s:
                done = s.scalar(select(func.count()).select_from(Order).where(
                    Order.id.in_([uuid.UUID(x) for x in ids]),
                    Order.status.in_(["CONFIRMED", "CANCELLED", "REQUIRES_ATTENTION"])))
            CHAOS_STATE["finished"] = done
            if crash_every and time.monotonic() - last_crash > crash_every and done < len(ids):
                last_crash = time.monotonic()
                set_crash(CrashIn(step_type=random.choice(["FLIGHT", "HOTEL", "TRANSFER", "INSURANCE"])))
            if done >= len(ids):
                break
            time.sleep(1)
    finally:
        try:
            sim.post("/sim/chaos/preset/normal")
            clear_crash()
        except Exception:  # noqa: BLE001
            pass
        CHAOS_STATE["running"] = False
        CHAOS_STATE["finished_at"] = utcnow().isoformat()


@app.post("/api/demo/chaos-run", dependencies=ADMIN)
def start_chaos(body: ChaosRunIn):
    if CHAOS_STATE.get("running"):
        raise HTTPException(409, "Хаос-прогон уже идёт")
    if AUTOPILOT.get("running"):
        raise HTTPException(409, "Сначала остановите автопилот")
    CHAOS_STATE.clear()
    CHAOS_STATE.update(running=True, total=body.n, created=0, finished=0, started_at=utcnow().isoformat(),
                       finished_at=None, probability=body.probability, crash_every_s=body.crash_every_s)
    threading.Thread(target=_chaos_run, args=(body.n, body.probability, body.crash_every_s), daemon=True).start()
    return CHAOS_STATE


@app.get("/api/demo/chaos-run")
def chaos_state():
    return CHAOS_STATE


# ------------------------------------------------------------------ автопилот (живая нагрузка для демо)
#
# Непрерывно создаёт заказы, и перед каждым с заданной вероятностью «вбрасывает» в имитаторы
# один сценарий сбоя из условия кейса. Так на экране «Монитор» система всё время что-то делает,
# а аудитор подтверждает, что каждый заказ завершился корректно.

SCENARIOS: list[dict] = [
    {"code": "happy", "title": "Без сбоев", "w": 26},
    {"code": "hotel_reject", "title": "Гостиница отказала → замена", "w": 12,
     "rules": [("hotel", "book", "REJECT", 1)], "policy": "AUTO"},
    {"code": "hotel_reject_ask", "title": "Гостиница отказала → спрашиваем клиента", "w": 6,
     "rules": [("hotel", "book", "REJECT", 1)], "policy": "ASK"},
    {"code": "hotel_reject_no_alt", "title": "Гостиница отказала, замены нет → откат", "w": 8,
     "rules": [("hotel", "book", "REJECT", 1), ("hotel", "alternatives", "NO_ALTERNATIVES", 1)], "policy": "AUTO"},
    {"code": "airline_timeout_booked", "title": "Таймаут авиа, но бронь создана", "w": 10,
     "rules": [("airline", "book", "TIMEOUT_BUT_BOOKED", 1)]},
    {"code": "hotel_timeout", "title": "Таймаут гостиницы, брони нет", "w": 7,
     "rules": [("hotel", "book", "TIMEOUT_NOT_BOOKED", 1)]},
    {"code": "transfer_503", "title": "Трансфер дважды ответил 503", "w": 6,
     "rules": [("transfer", "book", "ERROR_5XX", 2)]},
    {"code": "late_confirm", "title": "Страховая подтвердила с опозданием", "w": 4,
     "rules": [("insurance", "book", "LATE_CONFIRM", 1)]},
    {"code": "double_click", "title": "Тройное нажатие «Оплатить»", "w": 9, "repeat": 3},
    {"code": "worker_crash", "title": "Падение воркера посреди заказа", "w": 7, "crash": True},
    {"code": "cancel_flaky", "title": "Откат: отмена билета дважды падает", "w": 4,
     "rules": [("hotel", "book", "REJECT", 1), ("hotel", "alternatives", "NO_ALTERNATIVES", 1),
               ("airline", "cancel", "ERROR_5XX", 2)], "policy": "AUTO"},
    {"code": "cancel_fail", "title": "Отмена невозможна → оператор", "w": 1,
     "rules": [("hotel", "book", "REJECT", 1), ("hotel", "alternatives", "NO_ALTERNATIVES", 1),
               ("airline", "cancel", "ERROR_5XX", 5)], "policy": "AUTO"},
]
SCENARIO_BY_CODE = {x["code"]: x for x in SCENARIOS}
AUTOPILOT: dict = {"running": False, "interval_s": 6.0, "created": 0, "counts": {}}
_AP_LOCK = threading.Lock()


class AutopilotIn(BaseModel):
    running: bool
    interval_s: float = Field(6.0, ge=2, le=60)
    only: str | None = None          # прогнать только один сценарий (для показа конкретного случая)


def _sim_rules_pending(sim: httpx.Client) -> bool:
    """Не вбрасываем новый сбой, пока предыдущий одноразовый не «сработал», и не трогаем ручной хаос."""
    for r in sim.get("/sim/chaos").json():
        if r["mode"] in ("OK", "SLOW"):
            continue
        if r["remaining"] is None or r["remaining"] > 0:
            return True
    return False


def _random_order(strategy: str | None = None, policy: str = "AUTO") -> OrderIn:
    routes = [("OMS", "AER"), ("OMS", "MOW"), ("OMS", "LED"), ("OMS", "KZN"), ("MOW", "KGD")]
    frm, to = random.choice(routes)
    d1 = dt.date.today() + dt.timedelta(days=random.randint(14, 60))
    d2 = d1 + dt.timedelta(days=random.randint(3, 9))
    cat = suppliers.search({"from": frm, "to": to, "date_from": d1.isoformat(), "date_to": d2.isoformat(),
                            "travelers": 1})
    return OrderIn(
        trip=TripIn(**{"from": frm, "to": to, "date_from": d1.isoformat(), "date_to": d2.isoformat(), "travelers": 1}),
        flight_id=random.choice(cat["flights"])["id"], hotel_id=random.choice(cat["hotels"])["id"],
        transfer_id=random.choice(cat["transfers"])["id"] if random.random() < 0.8 else None,
        insurance_id=random.choice(cat["insurances"])["id"] if random.random() < 0.8 else None,
        strategy=strategy or random.choice(["HOLD_THEN_CONFIRM", "HOLD_THEN_CONFIRM", "SEQUENTIAL"]),
        replacement_policy=policy,
    )


def _autopilot_customers() -> None:
    """Автопилот играет и роль клиента: отвечает на предложение замены гостиницы."""
    with SessionLocal() as s:
        rows = s.execute(text("""
            SELECT o.id FROM orders o
            WHERE o.status = 'AWAITING_CUSTOMER' AND o.updated_at < now() - interval '3 seconds'
              AND o.idempotency_key LIKE 'autopilot-%'
        """)).all()
    for (oid,) in rows:
        try:
            decision(str(oid), DecisionIn(accept=random.random() < 0.75))
        except HTTPException:
            pass


def _autopilot_loop() -> None:
    sim = httpx.Client(base_url=SIM_URL, timeout=10)
    weights = [x["w"] for x in SCENARIOS]
    while AUTOPILOT.get("running"):
        started = time.monotonic()
        try:
            only = AUTOPILOT.get("only")
            sc = SCENARIO_BY_CODE[only] if only else random.choices(SCENARIOS, weights)[0]
            injected = True
            if _sim_rules_pending(sim):
                # Предыдущий одноразовый сбой ещё не сработал или кто-то включил хаос вручную: не вмешиваемся.
                if sc.get("rules") or sc.get("crash"):
                    sc, injected = SCENARIO_BY_CODE["happy"], False
            else:
                sim.post("/sim/chaos/preset/normal")
                for sup, op, mode, n in sc.get("rules", []):
                    sim.put(f"/sim/chaos/{sup}/{op}", json={"mode": mode, "remaining": n})
                if sc.get("crash"):
                    set_crash(CrashIn(step_type=random.choice(["FLIGHT", "HOTEL", "TRANSFER"])))
            body = _random_order(policy=sc.get("policy", random.choice(["AUTO", "ASK"])))
            key = f"autopilot-{uuid.uuid4()}"
            data, _ = create_order_core(body, key)
            for _ in range(sc.get("repeat", 1) - 1):
                create_order_core(body, key)        # тот же Idempotency-Key: заказ должен быть один
            with SessionLocal.begin() as s:
                log(s, uuid.UUID(data["order_id"]), "AUTOPILOT_SCENARIO",
                    f"🤖 Автопилот: сценарий «{sc['title']}»" + ("" if injected else " (предыдущий сбой ещё не сработал)"),
                    level="info", payload={"scenario": sc["code"]})
            with _AP_LOCK:
                AUTOPILOT["created"] += 1
                AUTOPILOT["counts"][sc["code"]] = AUTOPILOT["counts"].get(sc["code"], 0) + 1
                AUTOPILOT["last"] = {"order_id": data["order_id"], "scenario": sc["code"], "title": sc["title"]}
            _autopilot_customers()
        except Exception as e:  # noqa: BLE001  автопилот не должен падать из-за одного неудачного заказа
            AUTOPILOT["last_error"] = repr(e)
        while AUTOPILOT.get("running") and time.monotonic() - started < AUTOPILOT["interval_s"]:
            time.sleep(1)
            try:
                _autopilot_customers()
            except Exception:  # noqa: BLE001
                pass


@app.get("/api/demo/autopilot")
def autopilot_state():
    return {**AUTOPILOT, "scenarios": [{"code": x["code"], "title": x["title"]} for x in SCENARIOS]}


@app.post("/api/demo/autopilot", dependencies=ADMIN)
def autopilot_set(body: AutopilotIn):
    if body.only and body.only not in SCENARIO_BY_CODE:
        raise HTTPException(422, "Нет такого сценария")
    with _AP_LOCK:
        was = AUTOPILOT.get("running")
        AUTOPILOT.update(interval_s=body.interval_s, only=body.only)
        if body.running and not was:
            if CHAOS_STATE.get("running"):
                raise HTTPException(409, "Идёт хаос-прогон")
            AUTOPILOT.update(running=True, started_at=utcnow().isoformat(), last_error=None)
            threading.Thread(target=_autopilot_loop, daemon=True).start()
            with SessionLocal.begin() as s:
                log(s, None, "AUTOPILOT_ON", "🤖 Автопилот включён: заказы со случайными сбоями каждые "
                    f"{body.interval_s:g} с", level="info")
        elif not body.running and was:
            AUTOPILOT["running"] = False
            with SessionLocal.begin() as s:
                log(s, None, "AUTOPILOT_OFF", "🤖 Автопилот остановлен", level="info")
    return autopilot_state()


# ------------------------------------------------------------------ вход администратора и панель хаоса через API
#
# На публичном стенде смотреть можно всё (монитор, журналы, панель инженера), а управлять —
# только после входа: автопилот, хаос, «уронить воркер», сброс, действия оператора.

@app.get("/api/admin/status")
def admin_status(x_admin_token: str | None = Header(None)):
    if not ADMIN_TOKEN:
        return {"required": False, "admin": True}
    ok = hmac.compare_digest((x_admin_token or "").strip().encode(), ADMIN_TOKEN.encode())
    return {"required": True, "admin": ok}


class SimRuleIn(BaseModel):
    mode: str
    remaining: int | None = None
    probability: float = 1.0
    delay_ms: int = 0


@app.put("/api/admin/sim/chaos/{supplier}/{op}", dependencies=ADMIN)
def admin_sim_rule(supplier: str, op: str, body: SimRuleIn):
    r = httpx.put(f"{SIM_URL}/sim/chaos/{supplier}/{op}", json=body.model_dump(), timeout=10)
    if r.status_code >= 400:
        raise HTTPException(r.status_code, r.text)
    return r.json()


@app.post("/api/admin/sim/preset/{code}", dependencies=ADMIN)
def admin_sim_preset(code: str):
    r = httpx.post(f"{SIM_URL}/sim/chaos/preset/{code}", timeout=10)
    if r.status_code >= 400:
        raise HTTPException(r.status_code, r.text)
    return r.json()


# ------------------------------------------------------------------ «сломать следующий заказ» (для клиентского приложения)
#
# Эксперт в мобильном клиенте выбирает, какой сбой случится у партнёра. Правила одноразовые
# (remaining), поэтому сработают на ближайшем заказе и сами выключатся.

CLIENT_SCENARIOS = ["happy", "hotel_reject_ask", "hotel_reject_no_alt", "airline_timeout_booked",
                    "transfer_503", "worker_crash", "cancel_fail"]


class InjectIn(BaseModel):
    scenario: str


@app.get("/api/demo/scenarios")
def client_scenarios():
    return [{"code": c, "title": SCENARIO_BY_CODE[c]["title"]} for c in CLIENT_SCENARIOS]


def _attach_scenario(order_id: uuid.UUID, code: str) -> dict:
    """Сбой «для жюри» привязывается к id заказа ещё до его создания: сработает только на нём,
    даже если в это же время заказы оформляют другие люди или работает автопилот."""
    sc = SCENARIO_BY_CODE[code]
    rules = [{"supplier": sup, "op": op, "mode": mode, "remaining": n} for sup, op, mode, n in sc.get("rules", [])]
    if rules:
        suppliers.add_targeted(str(order_id), rules)
    if sc.get("crash"):
        with SessionLocal.begin() as s:
            s.merge(DemoFlag(key="crash_at", value=f"HOTEL:{order_id}"))
    return sc


@app.post("/api/demo/inject")
def inject(body: InjectIn):
    sc = SCENARIO_BY_CODE.get(body.scenario)
    if not sc or body.scenario not in CLIENT_SCENARIOS:
        raise HTTPException(422, "Нет такого сценария")
    if CHAOS_STATE.get("running"):
        raise HTTPException(409, "Идёт хаос-прогон, сбои уже включены")
    sim = httpx.Client(base_url=SIM_URL, timeout=10)
    sim.post("/sim/chaos/preset/normal")
    for sup, op, mode, n in sc.get("rules", []):
        sim.put(f"/sim/chaos/{sup}/{op}", json={"mode": mode, "remaining": n})
    if sc.get("crash"):
        set_crash(CrashIn(step_type="HOTEL"))
    with SessionLocal.begin() as s:
        log(s, None, "SCENARIO_INJECTED", f"🧪 Клиент выбрал сбой для следующего заказа: «{sc['title']}»",
            level="info", payload={"scenario": sc["code"]})
    return {"scenario": sc["code"], "title": sc["title"]}


# ------------------------------------------------------------------ сводка для экрана «Монитор»

@app.get("/api/live/summary")
def live_summary():
    with SessionLocal() as s:
        by_status = dict(s.execute(select(Order.status, func.count()).group_by(Order.status)).all())
        audits = s.execute(text("""
            SELECT count(*) AS n, count(*) FILTER (WHERE ok) AS ok FROM order_audits
        """)).one()
        cover_rows = s.execute(text("""
            SELECT c AS key, count(*) AS n FROM order_audits, jsonb_array_elements_text(covers) AS c
            WHERE ok GROUP BY c
        """)).all()
        recent = s.execute(
            select(OrderAudit, Order.trip).join(Order, Order.id == OrderAudit.order_id)
            .order_by(OrderAudit.audited_at.desc()).limit(14)).all()
        counters = dict(s.execute(text("""
            SELECT type, count(*) FROM order_events
            WHERE type IN ('STATUS_RESOLVED', 'IDEMPOTENT_REPLAY', 'WORKER_CRASHED', 'WORKER_TAKEOVER',
                           'STEP_UNKNOWN', 'HOTEL_REPLACED', 'STEP_COMPENSATED', 'RECONCILED')
            GROUP BY type
        """)).all())
        dup = s.execute(text("""
            SELECT count(*) FROM order_audits a, jsonb_array_elements(a.checks) ch
            WHERE ch->>'id' = 'no_dup' AND (ch->>'ok')::boolean = false
        """)).scalar()
        sup_requests = s.execute(text("SELECT count(*) FROM sim_requests")).scalar() if s.execute(
            text("SELECT to_regclass('sim_requests') IS NOT NULL")).scalar() else 0
    cover = {k: 0 for k in auditor.REQUIREMENTS}
    for k, n in cover_rows:
        cover[k] = n
    return {
        "orders": {"total": sum(by_status.values()), "by_status": by_status},
        "audit": {"checked": audits.n, "passed": audits.ok, "failed": audits.n - audits.ok, "duplicates": dup},
        "requirements": [{"key": k, "title": t, "orders": cover[k]} for k, t in auditor.REQUIREMENTS.items()],
        "counters": counters,
        "supplier_requests": sup_requests,
        "recent_audits": [{
            "order_id": str(a.order_id), "ok": a.ok, "status": a.order_status, "checks": a.checks,
            "covers": a.covers, "audited_at": a.audited_at.isoformat(),
            "route": f"{trip.get('from_name', '')} → {trip.get('to_name', '')}",
        } for a, trip in recent],
        "autopilot": {k: AUTOPILOT.get(k) for k in ("running", "interval_s", "created", "last", "only")},
        "live": {"clients": len(live.hub.clients), "db": live.hub.connected_db, "delivered": live.hub.delivered},
    }


@app.get("/api/live/suppliers")
def supplier_log(limit: int = 150):
    """Последние запросы к поставщикам (журнал имитаторов) — начальное заполнение ленты на «Мониторе»."""
    with SessionLocal() as s:
        if not s.execute(text("SELECT to_regclass('sim_requests') IS NOT NULL")).scalar():
            return []
        rows = s.execute(text("""
            SELECT id, supplier, op, idem_key, order_ref, booking_id, mode, http_status, note, created_at
            FROM sim_requests ORDER BY id DESC LIMIT :n
        """), {"n": min(limit, 500)}).mappings().all()
    return [{**dict(r), "idempotency_key": r["idem_key"], "created_at": r["created_at"].isoformat()}
            for r in reversed(rows)]


@app.get("/api/health")
def health():
    return {"ok": True}
