"""Сквозная проверка демо-сценариев через HTTP. Запуск при работающем стеке:

    python scripts/scenarios.py                 # все сценарии
    python scripts/scenarios.py crash triple    # выборочно

Перед прогоном БД демо очищается (POST /api/demo/reset).
"""
from __future__ import annotations

import datetime as dt
import sys
import time
import uuid

import httpx

API = "http://localhost:8000"
SIM = "http://localhost:8001"
c = httpx.Client(timeout=30)

D1 = (dt.date.today() + dt.timedelta(days=14)).isoformat()
D2 = (dt.date.today() + dt.timedelta(days=21)).isoformat()
TRIP = {"from": "OMS", "to": "AER", "date_from": D1, "date_to": D2, "travelers": 1}
TERMINAL = {"CONFIRMED", "CANCELLED", "REQUIRES_ATTENTION"}


def catalog():
    return c.get(f"{API}/api/catalog/search", params=TRIP).raise_for_status().json()


def body(strategy="HOLD_THEN_CONFIRM", policy="ASK", transfer=True, insurance=True):
    cat = catalog()
    return {
        "trip": TRIP, "flight_id": cat["flights"][0]["id"], "hotel_id": cat["hotels"][0]["id"],
        "transfer_id": cat["transfers"][0]["id"] if transfer else None,
        "insurance_id": cat["insurances"][0]["id"] if insurance else None,
        "strategy": strategy, "replacement_policy": policy,
    }


def preset(name):
    c.post(f"{SIM}/sim/chaos/preset/{name}").raise_for_status()


def create(b, key=None):
    r = c.post(f"{API}/api/orders", json=b, headers={"Idempotency-Key": key or str(uuid.uuid4())})
    r.raise_for_status()
    return r.json()


def order(oid):
    return c.get(f"{API}/api/orders/{oid}").raise_for_status().json()


def events(oid):
    return c.get(f"{API}/api/orders/{oid}/events").raise_for_status().json()


def wait(oid, statuses=TERMINAL, timeout=60):
    t = time.monotonic()
    while time.monotonic() - t < timeout:
        o = order(oid)
        if o["status"] in statuses:
            return o
        time.sleep(0.4)
    raise AssertionError(f"заказ {oid} не дошёл до {statuses}, сейчас {order(oid)['status']}")


def step(o, stype, rev=None):
    xs = [s for s in o["steps"] if s["type"] == stype]
    return xs[-1] if rev is None else next(s for s in xs if s["revision"] == rev)


def ledger(oid):
    return c.get(f"{SIM}/sim/ledger", params={"order_ref": oid}).raise_for_status().json()


def etypes(oid):
    return [e["type"] for e in events(oid)]


# ------------------------------------------------------------------ сценарии

def s_happy():
    preset("normal")
    o = wait(create(body())["order_id"])
    assert o["status"] == "CONFIRMED", o["status"]
    assert o["captured_amount"] == o["total_amount"], (o["captured_amount"], o["total_amount"])
    assert all(s["status"] == "CONFIRMED" for s in o["steps"])
    return f"CONFIRMED, списано {o['captured_amount']} из холда {o['hold_amount']}"


def s_hotel_replace_ask():
    preset("hotel_reject")
    oid = create(body(policy="ASK"))["order_id"]
    o = wait(oid, {"AWAITING_CUSTOMER"} | TERMINAL)
    assert o["status"] == "AWAITING_CUSTOMER", o["status"]
    assert o["offer"], "нет предложения замены"
    c.post(f"{API}/api/orders/{oid}/decision", json={"accept": True}).raise_for_status()
    o = wait(oid)
    assert o["status"] == "CONFIRMED", o["status"]
    assert step(o, "HOTEL", 0)["status"] == "FAILED" and step(o, "HOTEL", 1)["status"] == "CONFIRMED"
    return f"отказ → замена «{step(o, 'HOTEL', 1)['title']}» → CONFIRMED"


def s_hotel_replace_auto():
    preset("hotel_reject")
    o = wait(create(body(policy="AUTO"))["order_id"])
    assert o["status"] == "CONFIRMED", o["status"]
    assert "HOTEL_REPLACED" in etypes(o["id"])
    return "автозамена → CONFIRMED"


def s_compensate_hold():
    preset("hotel_reject_no_alt")
    o = wait(create(body(strategy="HOLD_THEN_CONFIRM"))["order_id"])
    assert o["status"] == "CANCELLED", o["status"]
    assert o["penalty_amount"] == 0, o["penalty_amount"]
    assert step(o, "FLIGHT")["status"] == "COMPENSATED"
    assert step(o, "TRANSFER")["status"] == "SKIPPED"
    lg = ledger(o["id"])
    assert all(b["status"] in ("CANCELLED", "RELEASED") for b in lg["bookings"]), lg["bookings"]
    return "отказ без замены → откат, штраф 0 ₽ (билет был только в резерве)"


def s_compensate_sequential():
    preset("hotel_reject_no_alt")
    o = wait(create(body(strategy="SEQUENTIAL"))["order_id"])
    assert o["status"] == "CANCELLED", o["status"]
    assert o["penalty_amount"] > 0
    pay = [b for b in ledger(o["id"])["bookings"] if b["supplier"] == "bank"][0]
    assert pay["status"] == "RELEASED" and pay["charged"] == o["penalty_amount"], pay
    return f"SEQUENTIAL: откат со штрафом {o['penalty_amount']} ₽, удержан из блокировки"


def s_triple_click_and_timeout():
    preset("airline_timeout_booked")
    b = body()
    key = str(uuid.uuid4())
    ids = {create(b, key)["order_id"] for _ in range(3)}
    assert len(ids) == 1, ids
    oid = ids.pop()
    r = c.post(f"{API}/api/orders", json={**b, "hotel_id": catalog()["hotels"][1]["id"]},
               headers={"Idempotency-Key": key})
    assert r.status_code == 422, r.status_code
    o = wait(oid)
    assert o["status"] == "CONFIRMED", o["status"]
    fl = step(o, "FLIGHT")
    assert fl["resolved_by_lookup"], fl
    lg = ledger(oid)
    assert lg["summary"]["airline"]["bookings"] == 1, lg["summary"]
    return (f"3 запроса → 1 заказ; таймаут авиа → статус по ключу → найдено; "
            f"у авиакомпании броней: {lg['summary']['airline']['bookings']}")


def s_timeout_not_booked():
    preset("hotel_timeout_not_booked")
    o = wait(create(body())["order_id"])
    assert o["status"] == "CONFIRMED", o["status"]
    h = step(o, "HOTEL")
    assert h["attempts"] == 2, h
    assert ledger(o["id"])["summary"]["hotel"]["bookings"] == 1
    return "таймаут без брони → проверка → повтор тем же ключом → 1 бронь"


def s_crash():
    preset("normal")
    c.post(f"{API}/api/demo/crash", json={"step_type": "HOTEL"}).raise_for_status()
    oid = create(body())["order_id"]
    o = wait(oid, timeout=60)
    ts = etypes(oid)
    assert o["status"] == "CONFIRMED", o["status"]
    assert "WORKER_CRASHED" in ts and "WORKER_TAKEOVER" in ts, ts
    assert "STATUS_RESOLVED" in ts, ts
    assert ledger(oid)["summary"]["hotel"]["bookings"] == 1
    return "воркер упал после ответа отеля → другой подхватил → статус по ключу → CONFIRMED, 1 бронь"


def s_cancel_flaky():
    preset("cancel_flaky")
    o = wait(create(body(strategy="SEQUENTIAL"))["order_id"])
    assert o["status"] == "CANCELLED", o["status"]
    assert step(o, "FLIGHT")["comp_attempts"] == 3, step(o, "FLIGHT")
    return "отмена билета: 503, 503, OK → CANCELLED"


def s_cancel_forever_ops():
    preset("cancel_fail_forever")
    oid = create(body())["order_id"]
    o = wait(oid, timeout=90)
    assert o["status"] == "REQUIRES_ATTENTION", o["status"]
    att = c.get(f"{API}/api/ops/attention").json()
    assert any(x["id"] == oid for x in att)
    preset("normal")
    st = step(o, "FLIGHT")
    assert st["status"] == "COMPENSATION_FAILED"
    assert step(o, "PAYMENT")["status"] == "CONFIRMED", "блокировка должна держаться до решения оператора"
    c.post(f"{API}/api/ops/steps/{st['id']}/retry-cancel").raise_for_status()
    o = wait(oid)
    assert o["status"] == "CANCELLED", o["status"]
    assert step(o, "PAYMENT")["status"] == "COMPENSATED"
    return "отмена невозможна → оператор (блокировка держится) → повтор → CANCELLED, блокировка снята"


def s_client_cancel():
    c.put(f"{SIM}/sim/chaos/hotel/book", json={"mode": "SLOW", "delay_ms": 2000}).raise_for_status()
    oid = create(body())["order_id"]
    for _ in range(50):
        if step(order(oid), "HOTEL")["status"] == "IN_PROGRESS":
            break
        time.sleep(0.1)
    c.post(f"{API}/api/orders/{oid}/cancel").raise_for_status()
    o = wait(oid)
    preset("normal")
    assert o["status"] == "CANCELLED", o["status"]
    assert all(b["status"] in ("CANCELLED", "RELEASED") for b in ledger(oid)["bookings"])
    return "отмена клиентом во время брони отеля → поздний ответ учтён → всё отменено"


def s_invariants():
    st = c.get(f"{API}/api/stats").json()
    inv = st["invariants"]
    assert inv["ok"], inv["violations"]
    return f"проверено {inv['checked']} заказов: дублей {inv['duplicates']}, сирот {inv['orphans']}"


SCENARIOS = {
    "happy": s_happy, "replace_ask": s_hotel_replace_ask, "replace_auto": s_hotel_replace_auto,
    "comp_hold": s_compensate_hold, "comp_seq": s_compensate_sequential, "triple": s_triple_click_and_timeout,
    "timeout": s_timeout_not_booked, "crash": s_crash, "cancel_flaky": s_cancel_flaky,
    "ops": s_cancel_forever_ops, "client_cancel": s_client_cancel, "invariants": s_invariants,
}


def main() -> int:
    names = sys.argv[1:] or list(SCENARIOS)
    c.post(f"{API}/api/demo/reset").raise_for_status()
    failed = 0
    for n in names:
        t = time.monotonic()
        try:
            msg = SCENARIOS[n]()
            print(f"✅ {n:14} {time.monotonic() - t:5.1f}s  {msg}", flush=True)
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"❌ {n:14} {time.monotonic() - t:5.1f}s  {e!r}", flush=True)
    preset("normal")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
