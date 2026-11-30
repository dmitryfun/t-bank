"""Воркер оркестратора. Запуск: python -m app.worker

Воркер не хранит состояние в памяти: всё лежит в PostgreSQL. Поэтому его можно
убить в любой момент (kill -9), а новый экземпляр продолжит с того же места.

Цикл: захватить готовый шаг (аренда) → записать намерение → вызвать поставщика →
записать результат → решить, что дальше (advance_order).
"""
from __future__ import annotations

import datetime as dt
import os
import random
import secrets
import socket
import threading
import time
import traceback
import uuid

from sqlalchemy import delete, select, text, update

from . import fsm, suppliers
from .db import (
    HEARTBEAT_STALE_SECONDS, LEASE_SECONDS, MAX_BOOK_ATTEMPTS, MAX_CANCEL_ATTEMPTS,
    SessionLocal, init_db, utcnow,
)
from .fsm import ACTION_TARGET, ACTION_TYPES, LABELS, log, move_step
from .models import DemoFlag, Order, Step, WorkerHeartbeat

WORKER_ID = f"w-{socket.gethostname()[:6]}-{secrets.token_hex(2)}"
fsm.ACTOR = WORKER_ID


def backoff(n: int) -> float:
    return min(0.8 * 2 ** max(0, n - 1), 4.0) + random.random() * 0.3


def short(key: str) -> str:
    return "…" + key[-13:]


# ------------------------------------------------------------------ инфраструктура

def heartbeat_loop() -> None:
    while True:
        try:
            with SessionLocal.begin() as s:
                s.execute(update(WorkerHeartbeat).where(WorkerHeartbeat.worker_id == WORKER_ID)
                          .values(last_seen=utcnow()))
        except Exception:  # noqa: BLE001  БД могла моргнуть: просто пробуем снова
            pass
        time.sleep(1)


def locked(s, step_id):
    """Заблокировать заказ (всегда первым), затем шаг. Единый порядок блокировок исключает дедлоки."""
    oid = s.scalar(select(Step.order_id).where(Step.id == step_id))
    order = fsm.lock_order(s, oid)
    step = s.execute(select(Step).where(Step.id == step_id).with_for_update()
                     .execution_options(populate_existing=True)).scalar_one()
    return order, step


def release(step: Step) -> None:
    step.locked_by = None
    step.locked_until = None


def bump_done(s) -> None:
    s.execute(update(WorkerHeartbeat).where(WorkerHeartbeat.worker_id == WORKER_ID)
              .values(steps_done=WorkerHeartbeat.steps_done + 1))


def claim():
    """Взять один готовый шаг. SKIP LOCKED: два воркера никогда не возьмут один и тот же шаг.
    Аренду упавшего воркера (нет heartbeat) можно перехватить сразу, не дожидаясь её истечения."""
    with SessionLocal.begin() as s:
        row = s.execute(text("""
            SELECT id, locked_by FROM order_steps
            WHERE status IN ('PENDING', 'IN_PROGRESS', 'UNKNOWN', 'COMPENSATING')
              AND next_attempt_at IS NOT NULL AND next_attempt_at <= now()
              AND (locked_by IS NULL OR locked_until < now() OR locked_by NOT IN (
                    SELECT worker_id FROM worker_heartbeat
                    WHERE last_seen > now() - make_interval(secs => :stale)))
            ORDER BY next_attempt_at
            FOR UPDATE SKIP LOCKED
            LIMIT 1
        """), {"stale": HEARTBEAT_STALE_SECONDS}).first()
        if row is None:
            return None
        s.execute(update(Step).where(Step.id == row.id).values(
            locked_by=WORKER_ID, locked_until=utcnow() + dt.timedelta(seconds=LEASE_SECONDS)))
        return row.id, row.locked_by


def maybe_crash(order_id, step_id, step_type: str) -> None:
    """Демо: «уронить оркестратор» сразу после ответа поставщика, ДО записи результата."""
    crash = False
    with SessionLocal.begin() as s:
        flag = s.get(DemoFlag, "crash_at", with_for_update=True)
        # «HOTEL» — упасть на любом заказе; «HOTEL:<id заказа>» — только на этом (выбор «для жюри»)
        if flag and flag.value in (step_type, f"{step_type}:{order_id}"):
            s.delete(flag)
            st = s.get(Step, step_id)
            log(s, order_id, "WORKER_CRASHED",
                f"💥 Воркер {WORKER_ID} аварийно завершён: ответ по шагу «{LABELS[step_type]}» получен, "
                f"но НЕ записан в БД", level="error", step=st)
            crash = True
    if crash:
        print(f"[{WORKER_ID}] CRASH (demo) at {step_type}", flush=True)
        os._exit(1)


# ------------------------------------------------------------------ прямой шаг

def build_request(order: Order, step: Step, steps: list[Step]) -> tuple[dict, str | None]:
    act = fsm.active_steps(steps)
    target_ref = None
    if step.type in ACTION_TYPES:
        target = next((x for x in act if x.type == ACTION_TARGET[step.type]), None)
        target_ref = target.supplier_ref if target else None
        body = {"amount": step.params.get("amount", step.price)} if step.type == "CAPTURE" else {}
        return body, target_ref
    body = {
        **step.params,
        "order_ref": str(order.id), "step_ref": str(step.id), "title": step.title,
        "offer_id": step.params.get("offer_id") or step.params.get("id"),
    }
    if step.type == "PAYMENT":
        body["amount"] = order.hold_amount
    else:
        body["amount"] = step.price
    if step.type == "FLIGHT":
        body["hold"] = order.strategy == "HOLD_THEN_CONFIRM"
    return body, target_ref


def abandon(s, order: Order, step: Step) -> None:
    move_step(s, step, "COMPENSATING")
    step.abandoned = True
    step.next_attempt_at = utcnow()
    log(s, order.id, "STEP_ABANDONED",
        f"✕ {LABELS[step.type]}: исход так и не удалось выяснить за {step.attempts} попыток. "
        f"Шаг считаем неуспешным и превентивно отменяем по ключу — на случай, если бронь всё же создалась",
        level="error", step=step)


def send(step_id, from_status: str) -> None:
    with SessionLocal.begin() as s:
        order, step = locked(s, step_id)
        if step.status != from_status:
            release(step)
            return
        if order.status != "PROCESSING":
            release(step)
            fsm.advance_order(s, order.id)
            return
        if step.attempts >= MAX_BOOK_ATTEMPTS:
            abandon(s, order, step)
            release(step)
            fsm.advance_order(s, order.id)
            return
        steps = fsm.load_steps(s, order.id)
        body, target_ref = build_request(order, step, steps)
        move_step(s, step, "IN_PROGRESS")      # write-ahead: намерение записано ДО вызова
        step.attempts += 1
        step.next_attempt_at = utcnow()  # повторно взять шаг можно, только если аренда моя истекла или я умер
        verb = "повтор с тем же ключом" if step.attempts > 1 else "запрос к поставщику"
        log(s, order.id, "STEP_REQUESTED",
            f"→ {LABELS[step.type]}: {verb} (попытка {step.attempts}, ключ {short(step.book_idem_key)})",
            step=step, payload={"idempotency_key": step.book_idem_key, "attempt": step.attempts})
        snap = dict(type=step.type, key=step.book_idem_key, body=body, target=target_ref,
                    order_id=order.id, trip=order.trip, revision=step.revision, policy=order.replacement_policy,
                    offer_id=step.params.get("offer_id") or step.params.get("id"),
                    max_price=step.price + max(0, order.hold_amount - order.total_amount))

    res = suppliers.execute(snap["type"], snap["key"], snap["body"], snap["target"])
    alts = None
    if res.kind == "REJECT" and snap["type"] == "HOTEL" and snap["revision"] == 0 and snap["policy"] != "NONE":
        alts = suppliers.alternatives(snap["trip"], snap["offer_id"] or "", snap["max_price"], str(snap["order_id"]))
    maybe_crash(snap["order_id"], step_id, snap["type"])
    finish(step_id, res, alts)


def finish(step_id, res: suppliers.Result, alts: list[dict] | None) -> None:
    with SessionLocal.begin() as s:
        order, step = locked(s, step_id)
        label = LABELS[step.type]
        if step.status != "IN_PROGRESS":
            # Пока мы ждали ответа, заказ ушёл в компенсацию (например, клиент нажал «Отменить»).
            if res.kind == "OK" and res.ref and not step.supplier_ref:
                step.supplier_ref = res.ref
            log(s, order.id, "LATE_RESPONSE",
                f"Поздний ответ по шагу «{label}» ({res.kind}); шаг уже в статусе {step.status} — учтём при отмене",
                level="warning", step=step)
            release(step)
            fsm.advance_order(s, order.id)
            return

        if res.kind == "OK":
            if step.type not in ACTION_TYPES:
                step.supplier_ref = res.ref or step.supplier_ref
            move_step(s, step, "CONFIRMED")
            step.last_error = None
            step.next_attempt_at = None
            ref = res.ref or step.supplier_ref or ""
            msg = f"✓ {label}: подтверждено, {ref} ({res.duration_ms} мс)"
            if res.data.get("replayed") or res.data.get("already"):
                msg += ". Поставщик вернул уже существующий результат по ключу — дубля нет"
            log(s, order.id, "STEP_CONFIRMED", msg, level="success", step=step,
                payload={"supplier_ref": ref, "http_status": res.http_status})
        elif res.kind == "REJECT":
            move_step(s, step, "FAILED")
            step.last_error = res.error
            step.next_attempt_at = None
            log(s, order.id, "STEP_FAILED", f"✕ {label}: отказ поставщика — {res.error}", level="error", step=step)
            if alts is not None:
                if alts:
                    best = alts[0]
                    order.offer = {**best, "price_diff": int(best["price"]) - step.price}
                    log(s, order.id, "ALTERNATIVES_FOUND",
                        f"🔍 Ищем замену: найдено вариантов {len(alts)}, лучший — «{best['name']}» "
                        f"{'★' * int(best.get('stars', 0))}, {fsm.rub(best['price'])}", step=step)
                else:
                    log(s, order.id, "ALTERNATIVES_EMPTY",
                        "🔍 Ищем замену: подходящих вариантов в пределах заблокированной суммы нет",
                        level="warning", step=step)
        else:
            move_step(s, step, "UNKNOWN")
            step.last_error = res.error
            delay = backoff(step.attempts)
            step.next_attempt_at = utcnow() + dt.timedelta(seconds=delay)
            log(s, order.id, "STEP_UNKNOWN",
                f"⏱ {label}: {res.error}. Исход неизвестен — бронь могла создаться. "
                f"Вслепую не повторяем: через {delay:.1f} с проверим статус по ключу",
                level="warning", step=step)
        release(step)
        bump_done(s)
        fsm.advance_order(s, order.id)


def resolve_unknown(step_id) -> None:
    with SessionLocal.begin() as s:
        order, step = locked(s, step_id)
        if step.status != "UNKNOWN":
            release(step)
            return
        steps = fsm.load_steps(s, order.id)
        _, target_ref = build_request(order, step, steps)
        snap = dict(type=step.type, key=step.book_idem_key, target=target_ref)
        log(s, order.id, "STATUS_QUERY",
            f"🔎 {LABELS[step.type]}: запрашиваем статус у поставщика по ключу {short(step.book_idem_key)}", step=step)

    res = suppliers.lookup(snap["type"], snap["key"], snap["target"])

    with SessionLocal.begin() as s:
        order, step = locked(s, step_id)
        if step.status != "UNKNOWN":
            if res.kind == "FOUND" and res.ref and not step.supplier_ref and step.type not in ACTION_TYPES:
                step.supplier_ref = res.ref
            release(step)
            fsm.advance_order(s, order.id)
            return
        label = LABELS[step.type]
        if res.kind == "FOUND":
            if step.type not in ACTION_TYPES:
                step.supplier_ref = res.ref
            move_step(s, step, "CONFIRMED")
            step.resolved_by_lookup = True
            step.last_error = None
            step.next_attempt_at = None
            log(s, order.id, "STATUS_RESOLVED",
                f"✓ {label}: бронь {res.ref} найдена у поставщика — запрос всё-таки прошёл. "
                f"Повторно НЕ бронируем, дубля нет", level="success", step=step)
            release(step)
            bump_done(s)
            fsm.advance_order(s, order.id)
            return
        if res.kind == "NOT_FOUND":
            log(s, order.id, "STATUS_NOT_FOUND",
                f"🔎 {label}: по ключу ничего не создано — безопасно повторяем запрос с тем же ключом", step=step)
            go_send = True
        else:
            go_send = False
            step.attempts += 1
            if step.attempts >= MAX_BOOK_ATTEMPTS:
                abandon(s, order, step)
                release(step)
                fsm.advance_order(s, order.id)
                return
            delay = backoff(step.attempts)
            step.next_attempt_at = utcnow() + dt.timedelta(seconds=delay)
            log(s, order.id, "STATUS_QUERY_FAILED",
                f"🔎 {label}: поставщик не ответил на запрос статуса ({res.error}), повтор через {delay:.1f} с",
                level="warning", step=step)
            release(step)
    if go_send:
        send(step_id, "UNKNOWN")


# ------------------------------------------------------------------ компенсация

def run_compensation(step_id) -> None:
    with SessionLocal.begin() as s:
        order, step = locked(s, step_id)
        if step.status != "COMPENSATING":
            release(step)
            return
        label = LABELS[step.type]
        if step.type in ACTION_TYPES:
            move_step(s, step, "COMPENSATED")
            log(s, order.id, "STEP_COMPENSATED", f"↩ {label}: отдельной отмены не требуется", step=step)
            release(step)
            fsm.advance_order(s, order.id)
            return
        charge = 0
        if step.type == "PAYMENT":
            steps = fsm.load_steps(s, order.id)
            charge = sum(x.penalty for x in steps if x.type != "PAYMENT")
        step.comp_attempts += 1
        step.next_attempt_at = utcnow()  # повторно взять шаг можно, только если аренда моя истекла или я умер
        what = "снятие блокировки" if step.type == "PAYMENT" else "отмена"
        log(s, order.id, "COMPENSATION_REQUESTED",
            f"↩ {label}: {what} у поставщика (попытка {step.comp_attempts}, ключ {short(step.cancel_idem_key)})",
            step=step)
        snap = dict(type=step.type, bkey=step.book_idem_key, ckey=step.cancel_idem_key, charge=charge,
                    order_ref=str(order.id))

    res = suppliers.cancel(snap["type"], snap["bkey"], snap["ckey"], snap["charge"], snap["order_ref"])

    with SessionLocal.begin() as s:
        order, step = locked(s, step_id)
        if step.status != "COMPENSATING":
            release(step)
            return
        label = LABELS[step.type]
        if res.kind == "OK":
            d = res.data
            if step.type == "PAYMENT":
                msg = (f"↩ {label}: блокировка {fsm.rub(order.hold_amount)} снята"
                       + (f", удержан штраф {fsm.rub(snap['charge'])}" if snap["charge"] else ", ничего не списано"))
            elif d.get("status") == "NOT_FOUND":
                msg = f"↩ {label}: у поставщика брони нет — отменять нечего (отмена идемпотентна)"
            elif d.get("already"):
                msg = f"↩ {label}: бронь уже была отменена ранее (повтор безопасен)"
            else:
                step.penalty = int(d.get("penalty") or 0)
                msg = f"↩ {label}: бронь {d.get('booking_id')} отменена" + (
                    f", штраф поставщика {fsm.rub(step.penalty)} (билет уже был выписан)" if step.penalty else ", без штрафа")
            move_step(s, step, "COMPENSATED")
            step.next_attempt_at = None
            step.last_error = None
            log(s, order.id, "STEP_COMPENSATED", msg, level="info", step=step)
        else:
            step.last_error = res.error
            if step.comp_attempts >= MAX_CANCEL_ATTEMPTS:
                move_step(s, step, "COMPENSATION_FAILED")
                step.next_attempt_at = None
                log(s, order.id, "COMPENSATION_FAILED",
                    f"‼ {label}: отмена не прошла за {step.comp_attempts} попыток ({res.error}). Нужен оператор",
                    level="error", step=step)
            else:
                delay = backoff(step.comp_attempts)
                step.next_attempt_at = utcnow() + dt.timedelta(seconds=delay)
                log(s, order.id, "COMPENSATION_RETRY",
                    f"↩ {label}: отмена не прошла ({res.error}), повтор с тем же ключом через {delay:.1f} с",
                    level="warning", step=step)
        release(step)
        bump_done(s)
        fsm.advance_order(s, order.id)


# ------------------------------------------------------------------ обработка шага

def process(step_id, prev_owner: str | None) -> None:
    with SessionLocal.begin() as s:
        st = s.get(Step, step_id)
        status = st.status
        if prev_owner and prev_owner != WORKER_ID:
            log(s, st.order_id, "WORKER_TAKEOVER",
                f"🔁 Воркер {WORKER_ID} подхватил шаг «{LABELS[st.type]}» после падения воркера {prev_owner}",
                level="warning", step=st, payload={"from": prev_owner})

    if status == "COMPENSATING":
        run_compensation(step_id)
        return
    if status == "IN_PROGRESS":
        # Шаг застрял в IN_PROGRESS: предыдущий воркер упал между вызовом и записью ответа.
        with SessionLocal.begin() as s:
            order, step = locked(s, step_id)
            if step.status == "IN_PROGRESS":
                move_step(s, step, "UNKNOWN")
                log(s, order.id, "RECOVERY",
                    f"♻ {LABELS[step.type]}: шаг был в процессе при падении — запрос мог дойти до поставщика. "
                    f"Сначала проверяем статус, а не бронируем заново", level="warning", step=step)
        status = "UNKNOWN"
    if status == "UNKNOWN":
        resolve_unknown(step_id)
    elif status == "PENDING":
        send(step_id, "PENDING")


# ------------------------------------------------------------------ фоновые задачи

def sweep() -> None:
    """Таймауты уровня заказа: решение клиента и общий дедлайн оформления."""
    with SessionLocal.begin() as s:
        rows = s.execute(text("""
            SELECT id FROM orders
            WHERE (status = 'AWAITING_CUSTOMER' AND decision_deadline_at < now())
               OR (status = 'PROCESSING' AND deadline_at < now())
            FOR UPDATE SKIP LOCKED LIMIT 5
        """)).all()
        for (oid,) in rows:
            order = fsm.lock_order(s, oid)
            steps = fsm.load_steps(s, oid)
            reason = ("Клиент не ответил на предложение замены вовремя"
                      if order.status == "AWAITING_CUSTOMER" else "Истёк срок оформления заказа")
            fsm.start_compensation(s, order, steps, reason)


def reconcile() -> None:
    """Сверка с поставщиками: брони-сироты (поздние подтверждения) у отменённых заказов отменяем.

    Выполняет один воркер за раз (advisory-lock), одним запросом к поставщикам на все свежие
    отменённые заказы. Раньше каждый воркер опрашивал каждого поставщика по каждому заказу —
    под нагрузкой это занимало воркеры вместо бронирования.
    """
    with SessionLocal.begin() as s:
        if not s.scalar(text("SELECT pg_try_advisory_xact_lock(4245)")):
            return
        ids = [str(r[0]) for r in s.execute(text("""
            SELECT id FROM orders WHERE status = 'CANCELLED' AND finished_at > now() - interval '15 minutes'
        """)).all()]
        if not ids:
            return
        try:
            orphans = suppliers.active_bookings(ids)
        except Exception:  # noqa: BLE001  поставщик недоступен — сверимся в следующий раз
            return
    stype_of = {"airline": "FLIGHT", "hotel": "HOTEL", "transfer": "TRANSFER", "insurance": "INSURANCE"}
    for b in orphans:
        stype = stype_of.get(b.get("supplier", ""))
        if not stype:
            continue
        res = suppliers.cancel(stype, b["idempotency_key"], f"reconcile:{b['booking_id']}")
        with SessionLocal.begin() as s:
            log(s, uuid.UUID(b["order_ref"]), "RECONCILED",
                f"🧹 Сверка: у поставщика осталась активная бронь {b['booking_id']} отменённого заказа — "
                + ("отменена" if res.kind == "OK" else f"отменить не удалось: {res.error}"),
                level="warning" if res.kind == "OK" else "error")


def main() -> None:
    init_db()
    with SessionLocal.begin() as s:
        s.execute(delete(WorkerHeartbeat).where(WorkerHeartbeat.last_seen < utcnow() - dt.timedelta(minutes=10)))
        s.merge(WorkerHeartbeat(worker_id=WORKER_ID, started_at=utcnow(), last_seen=utcnow(), steps_done=0))
    threading.Thread(target=heartbeat_loop, daemon=True).start()
    with SessionLocal.begin() as s:
        orphaned = s.scalar(text("""
            SELECT count(*) FROM order_steps
            WHERE status IN ('IN_PROGRESS', 'UNKNOWN', 'COMPENSATING') AND locked_by IS NOT NULL
              AND locked_by NOT IN (SELECT worker_id FROM worker_heartbeat
                                    WHERE last_seen > now() - make_interval(secs => :stale))
        """), {"stale": HEARTBEAT_STALE_SECONDS})
        log(s, None, "WORKER_STARTED",
            f"▶ Воркер {WORKER_ID} запущен" + (f"; найдено незавершённых шагов упавших воркеров: {orphaned}, подхватываем"
                                               if orphaned else ""),
            level="warning" if orphaned else "info")
    print(f"[{WORKER_ID}] started", flush=True)

    last_sweep = last_reconcile = 0.0
    while True:
        now = time.monotonic()
        try:
            if now - last_sweep > 1:
                last_sweep = now
                sweep()
            if now - last_reconcile > 10:
                last_reconcile = now
                reconcile()
        except Exception:  # noqa: BLE001
            traceback.print_exc()

        claimed = None
        try:
            claimed = claim()
            if claimed is None:
                time.sleep(0.2)
                continue
            process(*claimed)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            if claimed:
                try:
                    with SessionLocal.begin() as s:
                        st = s.get(Step, claimed[0], with_for_update=True)
                        if st is not None:
                            release(st)
                            st.next_attempt_at = utcnow() + dt.timedelta(seconds=2)
                            log(s, st.order_id, "WORKER_ERROR", f"Внутренняя ошибка воркера: {e!r}; повтор через 2 с",
                                level="error", step=st)
                except Exception:  # noqa: BLE001
                    traceback.print_exc()
            time.sleep(0.5)


if __name__ == "__main__":
    main()
