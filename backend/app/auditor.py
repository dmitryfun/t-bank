"""Аудитор: независимая проверка каждого завершённого заказа. Запуск: python -m app.auditor

Аудитор — отдельный процесс, он не участвует в оформлении и не доверяет оркестратору на слово.
Для каждого заказа, дошедшего до финального статуса, он берёт три источника:
  1) наше состояние (заказ и шаги в БД),
  2) журнал событий заказа (что и в каком порядке делал оркестратор),
  3) «бухгалтерию» поставщиков (какие брони и списания реально существуют у них),
и сверяет их с требованиями кейса. Результат пишется в журнал (AUDIT_PASSED / AUDIT_FAILED)
и в таблицу order_audits, откуда его берёт экран «Монитор».

Функция audit() чистая (без БД и сети), поэтому покрыта unit-тестами.
"""
from __future__ import annotations

import datetime as dt
import time
import traceback
from collections import Counter

from sqlalchemy import select, text

from . import fsm, suppliers
from .db import SessionLocal, init_db, utcnow
from .fsm import BOOKING_TYPES, LABELS, log
from .models import Event, Order, OrderAudit, Step

ACTOR = "auditor"
FINAL = ("CONFIRMED", "CANCELLED", "REQUIRES_ATTENTION")
ACTIVE = {"CONFIRMED", "HELD", "ISSUED", "CAPTURED"}
SUP_OF = {"FLIGHT": "airline", "HOTEL": "hotel", "TRANSFER": "transfer", "INSURANCE": "insurance"}
SUP_LABEL = {"airline": "авиакомпании", "hotel": "гостиницы", "transfer": "трансфера",
             "insurance": "страховой", "bank": "банка"}
SETTLE_SECONDS = 3      # дать сверке (reconciler) и поздним ответам осесть
GRACE_SECONDS = 40      # до этого срока непрошедшую проверку не фиксируем, а перепроверяем

# Требования кейса, которые может продемонстрировать заказ (ключ → подпись на экране «Монитор»).
REQUIREMENTS = {
    "status": "Единый статус заказа",
    "hotel_fail": "Отказ гостиницы обработан",
    "replaced": "Гостиница заменена",
    "compensated": "Компенсация выполнена",
    "no_dup": "Повтор без дубля",
    "ambiguous": "Таймаут разобран без слепого повтора",
    "recovered": "Продолжение после падения",
    "operator": "Передано оператору",
}


def rub(x: int | None) -> str:
    return fsm.rub(x)


def audit(order: dict, steps: list[dict], events: list[dict], ledger: dict) -> tuple[bool, list[dict], list[str]]:
    """Проверить заказ. order/steps/events — словари из БД, ledger — ответ /sim/ledger?order_ref=…

    Возвращает (всё ли в порядке, список проверок, какие требования кейса заказ продемонстрировал).
    """
    checks: list[dict] = []

    def check(cid: str, title: str, ok: bool, detail: str) -> None:
        checks.append({"id": cid, "title": title, "ok": bool(ok), "detail": detail})

    status = order["status"]
    bookings = ledger.get("bookings", [])
    requests = ledger.get("requests", [])
    by_type: dict[str, dict] = {}
    for st in steps:                                        # последняя ревизия каждого типа шага
        if st["type"] not in by_type or st["revision"] > by_type[st["type"]]["revision"]:
            by_type[st["type"]] = st
    act = list(by_type.values())
    types = [e["type"] for e in events]

    # 1. Единый статус: заказ в финальном статусе, и шаги ему не противоречат.
    if status == "CONFIRMED":
        bad = [LABELS[x["type"]] for x in act if x["critical"] and x["status"] != "CONFIRMED"]
        check("status", "Единый финальный статус", not bad,
              "Поездка подтверждена, все обязательные шаги подтверждены" if not bad
              else "Подтверждён заказ, но не подтверждены: " + ", ".join(bad))
    elif status == "CANCELLED":
        bad = [LABELS[x["type"]] for x in steps if x["status"] in ("CONFIRMED", "IN_PROGRESS", "UNKNOWN", "PENDING")
               and x["type"] not in ("TICKET_ISSUE", "CAPTURE")]
        check("status", "Единый финальный статус", not bad,
              "Заказ отменён, ни один шаг не остался подтверждённым" if not bad
              else "Отменён заказ, но не откатаны: " + ", ".join(bad))
    else:
        failed = [LABELS[x["type"]] for x in steps if x["status"] == "COMPENSATION_FAILED"]
        check("status", "Единый финальный статус", bool(failed),
              "Отмена не прошла автоматически (" + ", ".join(failed) + "), заказ у оператора, клиент видит «Проверяем вручную»"
              if failed else "Заказ у оператора без причины")

    # 2. Без дублей: у каждого поставщика не больше одной активной брони на позицию заказа.
    dup_details, dup_ok = [], True
    for stype in BOOKING_TYPES:
        sup = SUP_OF[stype]
        active_b = [b for b in bookings if b["supplier"] == sup and b["status"] in ACTIVE]
        expected = 1 if (status == "CONFIRMED" and stype in by_type and by_type[stype]["status"] == "CONFIRMED") else 0
        n_req = sum(1 for r in requests if r["supplier"] == sup and r["op"] == "book")
        if status == "CONFIRMED" and len(active_b) > expected:
            dup_ok = False
            dup_details.append(f"{SUP_LABEL[sup]}: лишних броней {len(active_b) - expected}")
        elif n_req > 1:
            dup_details.append(f"у {SUP_LABEL[sup]} запросов {n_req}, броней {len([b for b in bookings if b['supplier'] == sup])}")
    holds = [b for b in bookings if b["supplier"] == "bank"]
    if len(holds) > 1:
        dup_ok = False
        dup_details.append(f"блокировок в банке {len(holds)}")
    check("no_dup", "Ни одной двойной брони", dup_ok,
          ("; ".join(dup_details) if dup_details else "у каждого поставщика по одной брони на позицию")
          if dup_ok else "; ".join(dup_details))

    # 3. Наше состояние совпадает с реальностью у поставщиков.
    mismatch = []
    for stype in BOOKING_TYPES:
        sup = SUP_OF[stype]
        active_b = [b for b in bookings if b["supplier"] == sup and b["status"] in ACTIVE]
        st = by_type.get(stype)
        if status == "CONFIRMED" and st and st["status"] == "CONFIRMED":
            if not active_b:
                mismatch.append(f"{LABELS[stype]}: у нас подтверждено, у поставщика брони нет")
            elif st.get("supplier_ref") and st["supplier_ref"] not in {b["booking_id"] for b in active_b}:
                mismatch.append(f"{LABELS[stype]}: номер брони не совпадает")
        elif active_b:
            mismatch.append(f"{LABELS[stype]}: у поставщика осталась активная бронь {active_b[0]['booking_id']}")
    if status == "CONFIRMED":
        n = sum(1 for b in bookings if b["supplier"] != "bank" and b["status"] in ACTIVE)
        ok_detail = f"активных броней у поставщиков: {n}, все совпадают с заказом"
    elif status == "CANCELLED":
        ok_detail = "у поставщиков не осталось ни одной активной брони"
    else:
        ok_detail = "расхождения переданы оператору"
    check("consistency", "Состояние совпадает с поставщиками", not mismatch or status == "REQUIRES_ATTENTION",
          ok_detail if not mismatch else "; ".join(mismatch))

    # 4. Деньги: списали ровно за подтверждённое, при отмене блокировка снята.
    bank = holds[0] if holds else None
    if status == "CONFIRMED":
        expected_sum = sum(x["price"] for x in act if x["type"] in BOOKING_TYPES and x["status"] == "CONFIRMED")
        ok = (bank is not None and bank["status"] == "CAPTURED" and bank["charged"] == order["captured_amount"]
              == expected_sum and expected_sum <= order["hold_amount"])
        check("money", "Деньги сходятся", ok,
              f"заблокировано {rub(order['hold_amount'])}, списано {rub(bank['charged'] if bank else 0)} "
              f"= сумма подтверждённых позиций {rub(expected_sum)}" if ok else
              f"списано {rub(bank['charged'] if bank else 0)}, ожидалось {rub(expected_sum)} "
              f"(статус блокировки {bank['status'] if bank else 'нет'})")
    elif status == "CANCELLED":
        if bank is None:
            check("money", "Деньги сходятся", True, "блокировка не создавалась, деньги не трогали")
        else:
            ok = bank["status"] == "RELEASED" and bank["charged"] == order["penalty_amount"]
            check("money", "Деньги сходятся", ok,
                  (f"блокировка {rub(order['hold_amount'])} снята" +
                   (f", удержан только штраф {rub(bank['charged'])}" if bank["charged"] else ", не списано ни рубля"))
                  if ok else f"блокировка в статусе {bank['status']}, списано {rub(bank['charged'])}")
    else:
        # У оператора: клиентские деньги только заблокированы — не списаны и не отпущены раньше времени.
        ok = bank is None or (bank["status"] == "HELD" and bank["charged"] == 0)
        check("money", "Деньги сходятся", ok,
              "блокировка сохраняется до решения оператора, ничего не списано" if ok else
              f"блокировка в статусе {bank['status'] if bank else 'нет'}, списано {rub(bank['charged'] if bank else 0)}")

    # 5. Компенсации шли в обратном порядке.
    seq_of = {st["id"]: st["seq"] for st in steps}
    comp_seq = [seq_of.get(e["step_id"]) for e in events
                if e["type"] == "STEP_COMPENSATED" and e.get("step_id") in seq_of]
    comp_seq = [x for x in comp_seq if x is not None]
    if comp_seq:
        ok = all(a >= b for a, b in zip(comp_seq, comp_seq[1:]))
        names = []
        for e in events:
            if e["type"] == "STEP_COMPENSATED" and e.get("step_type"):
                names.append(LABELS[e["step_type"]].lower())
        check("reverse", "Откат в обратном порядке", ok, " → ".join(names) if ok else "порядок отмен нарушен: " + " → ".join(names))

    # 6. После таймаута нет слепого повтора: сначала запрос статуса по ключу.
    pending: dict[str, bool] = {}
    blind = 0
    for e in events:
        sid = e.get("step_id")
        if not sid:
            continue
        if e["type"] in ("STEP_UNKNOWN", "RECOVERY"):
            pending[sid] = True
        elif e["type"] in ("STATUS_QUERY", "STEP_COMPENSATING", "COMPENSATION_REQUESTED", "STEP_ABANDONED"):
            pending[sid] = False
        elif e["type"] == "STEP_REQUESTED" and pending.get(sid):
            blind += 1
    n_unknown = types.count("STEP_UNKNOWN") + types.count("RECOVERY")
    if n_unknown:
        found = types.count("STATUS_RESOLVED")
        check("ambiguous", "Неоднозначные ответы без слепого повтора", blind == 0,
              f"неоднозначных ответов {n_unknown}, каждый разобран запросом статуса по ключу"
              + (f"; бронь нашлась у поставщика {found} раз — дубль не создан" if found else "")
              if blind == 0 else f"повторов без проверки статуса: {blind}")

    # 7. Падение воркера не сломало заказ.
    crashes = types.count("WORKER_CRASHED")
    if crashes:
        took = types.count("WORKER_TAKEOVER") + types.count("RECOVERY")
        check("recovered", "Продолжение после падения", took > 0,
              f"воркер падал {crashes} раз, шаг подхвачен другим воркером, заказ доведён до конца"
              if took else "после падения шаг никто не подхватил")

    ok = all(c["ok"] for c in checks)

    covers = ["status"]
    hotel_failed = any(x["type"] == "HOTEL" and x["status"] == "FAILED" for x in steps)
    if hotel_failed:
        covers.append("hotel_fail")
    if "HOTEL_REPLACED" in types:
        covers.append("replaced")
    if any(e["type"] == "STEP_COMPENSATED" and e.get("step_type") in BOOKING_TYPES for e in events):
        covers.append("compensated")
    replays = types.count("IDEMPOTENT_REPLAY") + types.count("STATUS_RESOLVED")
    replays += sum(1 for r in requests if r["op"] == "book" and "существующая" in (r.get("note") or ""))
    if replays:
        covers.append("no_dup")
    if n_unknown:
        covers.append("ambiguous")
    if crashes or "WORKER_TAKEOVER" in types:
        covers.append("recovered")
    if status == "REQUIRES_ATTENTION" or "REQUIRES_ATTENTION" in types:
        covers.append("operator")
    return ok, checks, covers


# ------------------------------------------------------------------ процесс

def _as_dicts(o: Order, steps: list[Step], events: list[Event]) -> tuple[dict, list[dict], list[dict]]:
    od = {"id": str(o.id), "status": o.status, "hold_amount": o.hold_amount, "captured_amount": o.captured_amount,
          "penalty_amount": o.penalty_amount, "total_amount": o.total_amount}
    sd = [{"id": str(x.id), "type": x.type, "revision": x.revision, "seq": x.seq, "critical": x.critical,
           "status": x.status, "price": x.price, "supplier_ref": x.supplier_ref} for x in steps]
    ed = [{"id": e.id, "type": e.type, "step_id": str(e.step_id) if e.step_id else None, "step_type": e.step_type}
          for e in events]
    return od, sd, ed


def due_orders(limit: int = 10) -> list:
    with SessionLocal() as s:
        return [r[0] for r in s.execute(text("""
            SELECT o.id FROM orders o
            LEFT JOIN order_audits a ON a.order_id = o.id
            WHERE o.status IN ('CONFIRMED', 'CANCELLED', 'REQUIRES_ATTENTION')
              AND o.finished_at IS NOT NULL AND o.finished_at < now() - make_interval(secs => :settle)
              AND (a.order_id IS NULL OR a.order_status <> o.status)
            ORDER BY o.finished_at
            LIMIT :limit
        """), {"settle": SETTLE_SECONDS, "limit": limit}).all()]


def audit_one(oid) -> str:
    with SessionLocal() as s:
        o = s.get(Order, oid)
        steps = list(s.scalars(select(Step).where(Step.order_id == oid)))
        events = list(s.scalars(select(Event).where(Event.order_id == oid).order_by(Event.id)))
        od, sd, ed = _as_dicts(o, steps, events)
        age = (utcnow() - o.finished_at).total_seconds()
    ledger = suppliers.ledger(str(oid))
    ok, checks, covers = audit(od, sd, ed, ledger)
    if not ok and age < GRACE_SECONDS:
        return "later"   # возможно, сверка ещё не догнала позднее подтверждение — перепроверим
    passed = sum(1 for c in checks if c["ok"])
    with SessionLocal.begin() as s:
        s.merge(OrderAudit(order_id=oid, order_status=od["status"], ok=ok, checks=checks, covers=covers,
                           audited_at=utcnow()))
        shown = [REQUIREMENTS[c] for c in covers if c != "status"]
        msg = (f"🛡 Аудит: {passed}/{len(checks)} проверок пройдено. "
               + ("Заказ корректен" if ok else "НАЙДЕНО НАРУШЕНИЕ")
               + (f" · продемонстрировано: {', '.join(x.lower() for x in shown)}" if shown else ""))
        log(s, oid, "AUDIT_PASSED" if ok else "AUDIT_FAILED", msg, level="success" if ok else "error",
            payload={"checks": checks, "covers": covers, "status": od["status"]})
    return "ok" if ok else "fail"


def main() -> None:
    init_db()
    fsm.ACTOR = ACTOR
    with SessionLocal.begin() as s:
        log(s, None, "AUDITOR_STARTED", "🛡 Аудитор запущен: проверяет каждый завершённый заказ по данным поставщиков",
            level="info")
    print("[auditor] started", flush=True)
    while True:
        try:
            ids = due_orders()
            later = 0
            for oid in ids:
                if audit_one(oid) == "later":
                    later += 1
            if not ids or later == len(ids):
                time.sleep(1)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            time.sleep(2)


if __name__ == "__main__":
    main()
