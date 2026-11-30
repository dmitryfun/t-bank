"""Unit-тесты ядра: автомат состояний, решения саги, ключи идемпотентности, аудитор.

Тестируем функции по отдельности, без PostgreSQL, сети и воркеров: каждая проверка — один
вход и ожидаемый выход. Запуск: .venv/bin/python -m pytest backend/tests -q
Сценарии целиком (вся система со сбоями) проверяет scripts/scenarios.py.
"""
from __future__ import annotations

import datetime as dt
import uuid

import pytest

from app import auditor, fsm, worker
from app.api import OrderIn, request_hash
from app.models import Event, Order, Step


class FakeSession:
    """Заменяет сессию БД: функции саги только добавляют объекты (события, новые шаги)."""

    def __init__(self) -> None:
        self.added: list = []

    def add(self, obj) -> None:
        self.added.append(obj)

    def add_all(self, objs) -> None:
        self.added.extend(objs)

    def events(self) -> list[str]:
        return [x.type for x in self.added if isinstance(x, Event)]


def make_order(**kw) -> Order:
    base = dict(id=uuid.uuid4(), status="PROCESSING", strategy="HOLD_THEN_CONFIRM", replacement_policy="AUTO",
                trip={}, total_amount=50_000, hold_amount=57_500, penalty_amount=0, offer=None,
                idempotency_key="k", request_hash="h", deadline_at=fsm.utcnow() + dt.timedelta(minutes=10))
    base.update(kw)
    return Order(**base)


def make_steps(order: Order, **status) -> list[Step]:
    """Шаги заказа: PAYMENT, FLIGHT, HOTEL, TRANSFER (необязательный), TICKET_ISSUE, CAPTURE."""
    prices = {"PAYMENT": order.hold_amount, "FLIGHT": 30_000, "HOTEL": 18_000, "TRANSFER": 2_000}
    steps = []
    for t in ("PAYMENT", "FLIGHT", "HOTEL", "TRANSFER", "TICKET_ISSUE", "CAPTURE"):
        st = fsm.make_step(order, t, price=prices.get(t, 0), critical=t != "TRANSFER",
                           status=status.get(t, "WAITING"))
        st.penalty = 0
        st.attempts = 0
        st.comp_attempts = 0
        st.abandoned = False
        steps.append(st)
    return steps


def by_type(steps: list[Step], t: str) -> Step:
    return next(x for x in steps if x.type == t)


# ------------------------------------------------------------------ автомат шага и заказа

def test_allowed_step_transition():
    o = make_order()
    st = fsm.make_step(o, "FLIGHT", status="PENDING")
    fsm.move_step(FakeSession(), st, "IN_PROGRESS")
    assert st.status == "IN_PROGRESS"


def test_forbidden_step_transition_is_rejected_and_logged():
    """Повторный/запоздалый ответ не может вернуть подтверждённый шаг в работу."""
    o = make_order()
    st = fsm.make_step(o, "HOTEL", status="CONFIRMED")
    s = FakeSession()
    with pytest.raises(fsm.InvalidTransition):
        fsm.move_step(s, st, "IN_PROGRESS")
    assert st.status == "CONFIRMED"
    assert s.events() == ["INVALID_TRANSITION"]


def test_same_status_is_noop():
    """Двойное подтверждение CONFIRMED → CONFIRMED ничего не делает и ничего не пишет."""
    o = make_order()
    st = fsm.make_step(o, "HOTEL", status="CONFIRMED")
    s = FakeSession()
    fsm.move_step(s, st, "CONFIRMED")
    assert st.status == "CONFIRMED" and s.added == []


def test_cancelled_order_is_terminal():
    o = make_order(status="CANCELLED")
    with pytest.raises(fsm.InvalidTransition):
        fsm.move_order(FakeSession(), o, "PROCESSING")


def test_final_status_sets_finished_at():
    o = make_order()
    fsm.move_order(FakeSession(), o, "CONFIRMED")
    assert o.finished_at is not None


def test_every_status_reachable_only_through_table():
    """Из терминальных статусов шага нет выходов, кроме ручного разбора неудачной отмены."""
    outgoing = {a for a, _ in fsm.STEP_TRANSITIONS}
    assert "COMPENSATED" not in outgoing
    assert "SKIPPED" not in outgoing
    assert "FAILED" not in outgoing


# ------------------------------------------------------------------ идемпотентность

def test_idempotency_keys_are_deterministic_per_step():
    """Ключ вычисляется один раз при создании шага: все повторы идут с тем же ключом."""
    o = make_order()
    st = fsm.make_step(o, "FLIGHT")
    assert st.book_idem_key == f"{st.id}:book"
    assert st.cancel_idem_key == f"{st.id}:cancel"


def test_request_hash_detects_changed_body():
    body = {"trip": {"from": "OMS", "to": "AER", "date_from": "2026-12-20", "date_to": "2026-12-25", "travelers": 1},
            "flight_id": "F1", "hotel_id": "H1"}
    a = request_hash(OrderIn(**body))
    b = request_hash(OrderIn(**body))
    c = request_hash(OrderIn(**{**body, "hotel_id": "H2"}))
    assert a == b and a != c


def test_backoff_grows_and_is_capped():
    vals = [worker.backoff(n) for n in range(1, 8)]
    assert vals[0] < vals[2]
    assert all(v <= 4.3 for v in vals)


# ------------------------------------------------------------------ решения саги

def test_active_steps_take_latest_revision():
    o = make_order()
    old = fsm.make_step(o, "HOTEL", status="FAILED")
    new = fsm.make_step(o, "HOTEL", revision=1, status="CONFIRMED")
    assert fsm.active_steps([old, new]) == [new]


def test_next_step_starts_only_when_previous_done():
    o = make_order()
    steps = make_steps(o, PAYMENT="CONFIRMED", FLIGHT="CONFIRMED")
    fsm._advance_forward(FakeSession(), o, steps)
    assert by_type(steps, "HOTEL").status == "PENDING"
    assert by_type(steps, "TRANSFER").status == "WAITING"


def test_capture_charges_only_confirmed_items():
    """Трансфер не подтвердился (необязательный): списываем только подтверждённое."""
    o = make_order()
    steps = make_steps(o, PAYMENT="CONFIRMED", FLIGHT="CONFIRMED", HOTEL="CONFIRMED", TRANSFER="FAILED",
                       TICKET_ISSUE="CONFIRMED")
    fsm._advance_forward(FakeSession(), o, steps)
    cap = by_type(steps, "CAPTURE")
    assert cap.status == "PENDING"
    assert cap.price == 30_000 + 18_000


def test_order_confirmed_when_all_steps_done():
    o = make_order()
    steps = make_steps(o, PAYMENT="CONFIRMED", FLIGHT="CONFIRMED", HOTEL="CONFIRMED", TRANSFER="CONFIRMED",
                       TICKET_ISSUE="CONFIRMED", CAPTURE="CONFIRMED")
    by_type(steps, "CAPTURE").price = 50_000
    s = FakeSession()
    fsm._advance_forward(s, o, steps)
    assert o.status == "CONFIRMED" and o.captured_amount == 50_000
    assert "ORDER_CONFIRMED" in s.events()


def test_hotel_reject_with_auto_policy_creates_replacement():
    o = make_order(replacement_policy="AUTO",
                   offer={"id": "H2", "name": "Магнолия", "price": 19_000, "price_diff": 1_000, "title": "Магнолия"})
    steps = make_steps(o, PAYMENT="CONFIRMED", FLIGHT="CONFIRMED", HOTEL="FAILED")
    s = FakeSession()
    fsm._advance_forward(s, o, steps)
    new = [x for x in s.added if isinstance(x, Step)]
    assert len(new) == 1 and new[0].revision == 1 and new[0].status == "PENDING"
    assert o.total_amount == 51_000 and o.status == "PROCESSING"


def test_hotel_reject_with_ask_policy_waits_for_customer():
    o = make_order(replacement_policy="ASK",
                   offer={"id": "H2", "name": "Магнолия", "price": 19_000, "price_diff": 1_000})
    steps = make_steps(o, PAYMENT="CONFIRMED", FLIGHT="CONFIRMED", HOTEL="FAILED")
    fsm._advance_forward(FakeSession(), o, steps)
    assert o.status == "AWAITING_CUSTOMER" and o.decision_deadline_at is not None


def test_hotel_reject_without_replacement_starts_compensation():
    o = make_order(replacement_policy="NONE")
    steps = make_steps(o, PAYMENT="CONFIRMED", FLIGHT="CONFIRMED", HOTEL="FAILED")
    fsm._advance_forward(FakeSession(), o, steps)
    assert o.status == "COMPENSATING"
    assert by_type(steps, "FLIGHT").status == "COMPENSATING"   # билет отменяется первым
    assert by_type(steps, "PAYMENT").status == "CONFIRMED"     # блокировка денег снимается последней
    assert by_type(steps, "TRANSFER").status == "SKIPPED"


def test_unknown_step_is_cancelled_by_key_before_others():
    """Исход неизвестен (таймаут): бронь могла создаться, поэтому её тоже отменяем по ключу."""
    o = make_order(status="COMPENSATING")
    steps = make_steps(o, PAYMENT="CONFIRMED", FLIGHT="CONFIRMED", HOTEL="UNKNOWN")
    fsm.compensate_next(FakeSession(), o, steps)
    assert by_type(steps, "HOTEL").status == "COMPENSATING"
    assert by_type(steps, "FLIGHT").status == "CONFIRMED"


def test_compensation_finishes_with_cancelled_and_penalty():
    o = make_order(status="COMPENSATING")
    steps = make_steps(o, PAYMENT="COMPENSATED", FLIGHT="COMPENSATED", HOTEL="FAILED")
    by_type(steps, "FLIGHT").penalty = 5_100
    fsm.compensate_next(FakeSession(), o, steps)
    assert o.status == "CANCELLED" and o.penalty_amount == 5_100


def test_failed_compensation_goes_to_operator():
    o = make_order(status="COMPENSATING")
    steps = make_steps(o, PAYMENT="COMPENSATED", FLIGHT="COMPENSATION_FAILED", HOTEL="FAILED")
    s = FakeSession()
    fsm.compensate_next(s, o, steps)
    assert o.status == "REQUIRES_ATTENTION" and "REQUIRES_ATTENTION" in s.events()
    assert fsm.client_status(o)["title"] == "Проверяем вручную"


def test_hold_is_kept_while_cancellation_failed():
    """Билет не отменился → блокировку клиента не снимаем: ждём оператора."""
    o = make_order(status="COMPENSATING")
    steps = make_steps(o, PAYMENT="CONFIRMED", FLIGHT="COMPENSATION_FAILED", HOTEL="FAILED")
    fsm.compensate_next(FakeSession(), o, steps)
    assert o.status == "REQUIRES_ATTENTION"
    assert by_type(steps, "PAYMENT").status == "CONFIRMED"


def test_hold_released_after_operator_resolves():
    o = make_order(status="COMPENSATING")
    steps = make_steps(o, PAYMENT="CONFIRMED", FLIGHT="COMPENSATED", HOTEL="FAILED")
    fsm.compensate_next(FakeSession(), o, steps)
    assert by_type(steps, "PAYMENT").status == "COMPENSATING"


# ------------------------------------------------------------------ аудитор

def _audit_input(status="CONFIRMED"):
    oid = str(uuid.uuid4())
    order = {"id": oid, "status": status, "hold_amount": 57_500, "captured_amount": 48_000, "penalty_amount": 0}
    steps = [
        {"id": "p", "type": "PAYMENT", "revision": 0, "seq": 0, "critical": True, "status": "CONFIRMED", "price": 57_500, "supplier_ref": "PAY-1"},
        {"id": "f", "type": "FLIGHT", "revision": 0, "seq": 1, "critical": True, "status": "CONFIRMED", "price": 30_000, "supplier_ref": "AIR-1"},
        {"id": "h", "type": "HOTEL", "revision": 0, "seq": 2, "critical": True, "status": "CONFIRMED", "price": 18_000, "supplier_ref": "HTL-1"},
        {"id": "c", "type": "CAPTURE", "revision": 0, "seq": 6, "critical": True, "status": "CONFIRMED", "price": 48_000, "supplier_ref": None},
    ]
    ledger = {"bookings": [
        {"booking_id": "PAY-1", "supplier": "bank", "status": "CAPTURED", "charged": 48_000},
        {"booking_id": "AIR-1", "supplier": "airline", "status": "ISSUED", "charged": 0},
        {"booking_id": "HTL-1", "supplier": "hotel", "status": "CONFIRMED", "charged": 0},
    ], "requests": []}
    return order, steps, [], ledger


def test_audit_passes_for_correct_order():
    ok, checks, covers = auditor.audit(*_audit_input())
    assert ok, checks
    assert "status" in covers


def test_audit_catches_duplicate_booking():
    order, steps, events, ledger = _audit_input()
    ledger["bookings"].append({"booking_id": "HTL-2", "supplier": "hotel", "status": "CONFIRMED", "charged": 0})
    ok, checks, _ = auditor.audit(order, steps, events, ledger)
    assert not ok
    assert not next(c for c in checks if c["id"] == "no_dup")["ok"]


def test_audit_catches_blind_retry_after_timeout():
    order, steps, _, ledger = _audit_input()
    events = [{"id": 1, "type": "STEP_REQUESTED", "step_id": "h", "step_type": "HOTEL"},
              {"id": 2, "type": "STEP_UNKNOWN", "step_id": "h", "step_type": "HOTEL"},
              {"id": 3, "type": "STEP_REQUESTED", "step_id": "h", "step_type": "HOTEL"}]   # повтор без проверки статуса
    ok, checks, _ = auditor.audit(order, steps, events, ledger)
    assert not ok and not next(c for c in checks if c["id"] == "ambiguous")["ok"]


def test_audit_accepts_status_query_after_timeout():
    order, steps, _, ledger = _audit_input()
    events = [{"id": 1, "type": "STEP_REQUESTED", "step_id": "h", "step_type": "HOTEL"},
              {"id": 2, "type": "STEP_UNKNOWN", "step_id": "h", "step_type": "HOTEL"},
              {"id": 3, "type": "STATUS_QUERY", "step_id": "h", "step_type": "HOTEL"},
              {"id": 4, "type": "STATUS_RESOLVED", "step_id": "h", "step_type": "HOTEL"}]
    ok, _, covers = auditor.audit(order, steps, events, ledger)
    assert ok and "ambiguous" in covers and "no_dup" in covers


def test_audit_catches_booking_left_after_cancel():
    order, steps, events, ledger = _audit_input("CANCELLED")
    order["penalty_amount"] = 0
    for st in steps:
        st["status"] = "COMPENSATED"
    ledger["bookings"][0].update(status="RELEASED", charged=0)
    ledger["bookings"][1]["status"] = "CANCELLED"     # билет отменён, а отель остался активным
    ok, checks, _ = auditor.audit(order, steps, events, ledger)
    assert not ok and not next(c for c in checks if c["id"] == "consistency")["ok"]


def test_audit_checks_reverse_compensation_order():
    order, steps, _, ledger = _audit_input("CANCELLED")
    for st in steps:
        st["status"] = "COMPENSATED"
    ledger["bookings"] = [{"booking_id": "PAY-1", "supplier": "bank", "status": "RELEASED", "charged": 0}]
    wrong = [{"id": 1, "type": "STEP_COMPENSATED", "step_id": "p", "step_type": "PAYMENT"},
             {"id": 2, "type": "STEP_COMPENSATED", "step_id": "f", "step_type": "FLIGHT"}]
    ok, checks, _ = auditor.audit(order, steps, wrong, ledger)
    assert not ok and not next(c for c in checks if c["id"] == "reverse")["ok"]
