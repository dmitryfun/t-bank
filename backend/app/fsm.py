"""Конечные автоматы шага и заказа, а также логика саги (что делать дальше).

Все функции здесь вызываются ВНУТРИ транзакции, в которой строка заказа уже
заблокирована (SELECT … FOR UPDATE). Поэтому решения по одному заказу никогда
не принимаются параллельно, даже если воркеров несколько.
"""
from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import DECISION_SECONDS, utcnow
from .models import Event, Order, Step

ACTOR = "api"  # кто пишет события: api или id воркера

LABELS = {
    "PAYMENT": "Блокировка средств",
    "FLIGHT": "Авиабилет",
    "HOTEL": "Гостиница",
    "TRANSFER": "Трансфер",
    "INSURANCE": "Страховка",
    "TICKET_ISSUE": "Выписка билета",
    "CAPTURE": "Списание оплаты",
}
SUPPLIER = {
    "PAYMENT": "bank", "FLIGHT": "airline", "HOTEL": "hotel", "TRANSFER": "transfer",
    "INSURANCE": "insurance", "TICKET_ISSUE": "airline", "CAPTURE": "bank",
}
SEQ = {"PAYMENT": 0, "FLIGHT": 1, "HOTEL": 2, "TRANSFER": 3, "INSURANCE": 4, "TICKET_ISSUE": 5, "CAPTURE": 6}
BOOKING_TYPES = ("FLIGHT", "HOTEL", "TRANSFER", "INSURANCE")
ACTION_TYPES = ("TICKET_ISSUE", "CAPTURE")  # действия над уже существующей бронью
ACTION_TARGET = {"TICKET_ISSUE": "FLIGHT", "CAPTURE": "PAYMENT"}

STEP_TRANSITIONS: set[tuple[str, str]] = {
    ("WAITING", "PENDING"), ("WAITING", "SKIPPED"),
    ("PENDING", "IN_PROGRESS"), ("PENDING", "SKIPPED"), ("PENDING", "COMPENSATING"),
    ("IN_PROGRESS", "CONFIRMED"), ("IN_PROGRESS", "FAILED"), ("IN_PROGRESS", "UNKNOWN"),
    ("UNKNOWN", "CONFIRMED"), ("UNKNOWN", "IN_PROGRESS"), ("UNKNOWN", "COMPENSATING"), ("UNKNOWN", "FAILED"),
    ("CONFIRMED", "COMPENSATING"), ("CONFIRMED", "COMPENSATED"),
    ("COMPENSATING", "COMPENSATED"), ("COMPENSATING", "COMPENSATION_FAILED"),
    ("COMPENSATION_FAILED", "COMPENSATING"), ("COMPENSATION_FAILED", "COMPENSATED"),
}
ORDER_TRANSITIONS: set[tuple[str, str]] = {
    ("PROCESSING", "CONFIRMED"), ("PROCESSING", "AWAITING_CUSTOMER"), ("PROCESSING", "COMPENSATING"),
    ("AWAITING_CUSTOMER", "PROCESSING"), ("AWAITING_CUSTOMER", "COMPENSATING"),
    ("COMPENSATING", "CANCELLED"), ("COMPENSATING", "REQUIRES_ATTENTION"),
    ("REQUIRES_ATTENTION", "COMPENSATING"), ("REQUIRES_ATTENTION", "CANCELLED"),
}


class InvalidTransition(Exception):
    pass


def log(s: Session, order_id, etype: str, message: str, *, level: str = "info",
        step: Step | None = None, payload: dict | None = None) -> None:
    s.add(Event(
        order_id=order_id, step_id=step.id if step else None, step_type=step.type if step else None,
        type=etype, level=level, message=message, actor=ACTOR, payload=payload or {},
    ))


def move_step(s: Session, step: Step, to: str) -> None:
    if step.status == to:
        return
    if (step.status, to) not in STEP_TRANSITIONS:
        log(s, step.order_id, "INVALID_TRANSITION",
            f"Недопустимый переход шага {step.status} → {to} проигнорирован", level="warning", step=step)
        raise InvalidTransition(f"{step.type}: {step.status} → {to}")
    step.status = to


def move_order(s: Session, order: Order, to: str) -> None:
    if order.status == to:
        return
    if (order.status, to) not in ORDER_TRANSITIONS:
        raise InvalidTransition(f"order: {order.status} → {to}")
    order.status = to
    if to in ("CONFIRMED", "CANCELLED", "REQUIRES_ATTENTION"):
        order.finished_at = utcnow()


def lock_order(s: Session, order_id) -> Order:
    order = s.execute(
        select(Order).where(Order.id == order_id).with_for_update().execution_options(populate_existing=True)
    ).scalar_one()
    return order


def load_steps(s: Session, order_id) -> list[Step]:
    return list(s.execute(
        select(Step).where(Step.order_id == order_id).order_by(Step.seq, Step.revision)
        .with_for_update().execution_options(populate_existing=True)
    ).scalars())


def active_steps(steps: list[Step]) -> list[Step]:
    """Последняя ревизия каждого типа шага (после замены отеля старый шаг остаётся в истории)."""
    latest: dict[str, Step] = {}
    for st in steps:
        if st.type not in latest or st.revision > latest[st.type].revision:
            latest[st.type] = st
    return sorted(latest.values(), key=lambda x: x.seq)


def make_step(order: Order, stype: str, *, revision: int = 0, params: dict | None = None,
              price: int = 0, title: str = "", critical: bool = True, status: str = "WAITING") -> Step:
    sid = uuid.uuid4()
    return Step(
        id=sid, order_id=order.id, type=stype, revision=revision, seq=SEQ[stype], critical=critical,
        status=status, title=title or LABELS[stype], params=params or {}, price=price,
        book_idem_key=f"{sid}:book", cancel_idem_key=f"{sid}:cancel",
        next_attempt_at=utcnow() if status == "PENDING" else None,
    )


def rub(x: int | None) -> str:
    return f"{(x or 0):,}".replace(",", " ") + " ₽"


# ------------------------------------------------------------------ сага

def advance_order(s: Session, order_id) -> None:
    """Решить, что делать с заказом дальше. Вызывать после любого изменения шага."""
    order = lock_order(s, order_id)
    steps = load_steps(s, order_id)
    if order.status == "PROCESSING":
        _advance_forward(s, order, steps)
    elif order.status == "COMPENSATING":
        compensate_next(s, order, steps)


def _advance_forward(s: Session, order: Order, steps: list[Step]) -> None:
    act = active_steps(steps)

    failed = [x for x in act if x.critical and (x.status == "FAILED" or x.abandoned)]
    if failed:
        f = failed[0]
        if f.abandoned and f.status == "COMPENSATING":
            return  # ждём превентивной отмены шага с неизвестным исходом
        if (f.type == "HOTEL" and f.revision == 0 and order.replacement_policy != "NONE"
                and order.offer):
            if order.replacement_policy == "AUTO":
                create_replacement(s, order, f, auto=True)
            else:
                move_order(s, order, "AWAITING_CUSTOMER")
                order.decision_deadline_at = utcnow() + dt.timedelta(seconds=DECISION_SECONDS)
                o = order.offer
                log(s, order.id, "AWAITING_CUSTOMER",
                    f"Нужно решение клиента: заменить на «{o['name']}» (разница {o['price_diff']:+,} ₽)"
                    .replace(",", " "), level="warning", step=f)
            return
        reason = f"{LABELS[f.type]}: {f.last_error or 'не удалось подтвердить'}"
        if f.type == "HOTEL" and order.replacement_policy != "NONE" and not order.offer:
            reason = "Гостиница отказала, подходящей замены нет"
        start_compensation(s, order, steps, reason)
        return

    busy = [x for x in act if x.status in ("PENDING", "IN_PROGRESS", "UNKNOWN", "COMPENSATING")]
    if busy:
        return

    waiting = [x for x in act if x.status == "WAITING"]
    if waiting:
        nxt = waiting[0]
        if nxt.type == "CAPTURE":
            amount = sum(x.price for x in act if x.type in BOOKING_TYPES and x.status == "CONFIRMED")
            nxt.params = {**nxt.params, "amount": amount}
            nxt.price = amount
        move_step(s, nxt, "PENDING")
        nxt.next_attempt_at = utcnow()
        return

    # Все шаги прошли.
    failed_optional = [x for x in act if not x.critical and (x.status == "FAILED" or x.abandoned)]
    capture = next((x for x in act if x.type == "CAPTURE"), None)
    order.captured_amount = capture.price if capture else None
    move_order(s, order, "CONFIRMED")
    extra = ""
    if failed_optional:
        extra = " Не удалось: " + ", ".join(LABELS[x.type].lower() for x in failed_optional) + " — деньги за них не списаны."
    log(s, order.id, "ORDER_CONFIRMED",
        f"Поездка подтверждена. Списано {rub(order.captured_amount)} из заблокированных {rub(order.hold_amount)}.{extra}",
        level="success")


def start_compensation(s: Session, order: Order, steps: list[Step], reason: str) -> None:
    move_order(s, order, "COMPENSATING")
    order.failure_reason = reason
    order.offer = None
    log(s, order.id, "COMPENSATION_STARTED",
        f"Запуск компенсации: {reason}. Отменяем подтверждённые шаги в обратном порядке.", level="warning")
    compensate_next(s, order, steps)


def compensate_next(s: Session, order: Order, steps: list[Step]) -> None:
    """Компенсация по одному шагу за раз, от последнего к первому."""
    while True:
        # Пока идёт вызов поставщика по шагу, ждём: его результат придёт и тоже будет учтён.
        if any(x.status in ("IN_PROGRESS", "COMPENSATING") for x in steps):
            return
        for x in steps:
            if x.status == "UNKNOWN":
                # Исход неизвестен: бронь могла создаться. Отменяем по тому же ключу.
                move_step(s, x, "COMPENSATING")
                x.next_attempt_at = utcnow()
                log(s, order.id, "STEP_COMPENSATING",
                    f"↩ {LABELS[x.type]}: исход неизвестен, отправляем отмену по ключу идемпотентности",
                    level="warning", step=x)
                return
        for x in steps:
            if x.status in ("WAITING", "PENDING"):
                move_step(s, x, "SKIPPED")
        todo = sorted([x for x in steps if x.status == "CONFIRMED"], key=lambda x: x.seq, reverse=True)
        if todo:
            x = todo[0]
            if x.type == "PAYMENT" and any(y.status == "COMPENSATION_FAILED" for y in steps):
                # Какая-то бронь не отменилась: у поставщика может остаться долг (например, штраф за билет).
                # Блокировку клиента не снимаем, пока оператор не закроет отмену, — потом откат продолжится.
                break
            if x.type in ACTION_TYPES:
                move_step(s, x, "COMPENSATED")
                log(s, order.id, "STEP_COMPENSATED",
                    f"↩ {LABELS[x.type]}: отдельной отмены не требуется (отменяется вместе с бронью)", step=x)
                continue
            move_step(s, x, "COMPENSATING")
            x.next_attempt_at = utcnow()
            log(s, order.id, "STEP_COMPENSATING", f"↩ {LABELS[x.type]}: ставим в очередь на отмену", step=x)
            return
        break

    order.penalty_amount = sum(x.penalty for x in steps if x.type != "PAYMENT")
    if any(x.status == "COMPENSATION_FAILED" for x in steps):
        move_order(s, order, "REQUIRES_ATTENTION")
        held = any(x.type == "PAYMENT" and x.status == "CONFIRMED" for x in steps)
        log(s, order.id, "REQUIRES_ATTENTION",
            "Не все отмены прошли автоматически. Заказ передан оператору на ручной разбор."
            + (f" Блокировка {rub(order.hold_amount)} сохраняется до решения — деньги не списаны." if held else ""),
            level="error")
        return
    move_order(s, order, "CANCELLED")
    if order.penalty_amount:
        money = f"Удержан штраф поставщика {rub(order.penalty_amount)}, остальное разблокировано."
    else:
        money = f"Блокировка {rub(order.hold_amount)} снята полностью, клиент не потерял ни рубля."
    log(s, order.id, "ORDER_CANCELLED", f"Заказ отменён, все шаги откатаны. {money}", level="info")


def create_replacement(s: Session, order: Order, failed: Step, *, auto: bool) -> Step:
    o = order.offer or {}
    new = make_step(
        order, "HOTEL", revision=failed.revision + 1, status="PENDING", price=int(o["price"]),
        title=o.get("title", "Гостиница"),
        params={k: o[k] for k in ("id", "title", "name", "city", "date_from", "date_to", "price", "subtitle", "stars")
                if k in o} | {"offer_id": o["id"]},
    )
    s.add(new)
    order.total_amount += int(o.get("price_diff", 0))
    order.offer = None
    order.decision_deadline_at = None
    if order.status == "AWAITING_CUSTOMER":
        move_order(s, order, "PROCESSING")
    how = "автоматически" if auto else "с согласия клиента"
    log(s, order.id, "HOTEL_REPLACED",
        f"Замена гостиницы {how}: «{o.get('name')}», {rub(o.get('price'))}. Бронируем заново новым шагом.",
        level="success", step=new)
    return new


# ------------------------------------------------------------------ человекочитаемые статусы

def client_status(order: Order) -> dict:
    st = order.status
    if st == "PROCESSING":
        return {"title": "Оформляем поездку", "subtitle": "Бронируем у партнёров, обычно это занимает до минуты", "tone": "progress"}
    if st == "AWAITING_CUSTOMER":
        return {"title": "Нужно ваше решение", "subtitle": "Гостиница не подтвердила бронь, мы нашли замену", "tone": "warning"}
    if st == "CONFIRMED":
        return {"title": "Поездка подтверждена", "subtitle": f"Списано {rub(order.captured_amount)}. Документы придут в приложение", "tone": "success"}
    if st == "COMPENSATING":
        return {"title": "Отменяем бронирования", "subtitle": order.failure_reason or "Возвращаем всё как было", "tone": "warning"}
    if st == "CANCELLED":
        if order.penalty_amount:
            sub = f"Штраф авиакомпании {rub(order.penalty_amount)}, остальная сумма разблокирована"
        else:
            sub = "Блокировка на карте снята, деньги не списывались"
        return {"title": "Заказ отменён", "subtitle": sub, "tone": "neutral"}
    if st == "REQUIRES_ATTENTION":
        t = (order.finished_at or utcnow()) + dt.timedelta(hours=2)
        return {"title": "Проверяем вручную", "subtitle": f"Специалист завершит отмену, ответим до {t.astimezone().strftime('%H:%M')}", "tone": "danger"}
    return {"title": st, "subtitle": "", "tone": "neutral"}


STEP_CLIENT = {
    "WAITING": "В очереди",
    "PENDING": "Готовим запрос",
    "IN_PROGRESS": "Бронируем…",
    "UNKNOWN": "Уточняем у партнёра",
    "CONFIRMED": "Подтверждено",
    "FAILED": "Не удалось",
    "COMPENSATING": "Отменяем…",
    "COMPENSATED": "Отменено",
    "COMPENSATION_FAILED": "Отменяем вручную",
    "SKIPPED": "Не понадобилось",
}
