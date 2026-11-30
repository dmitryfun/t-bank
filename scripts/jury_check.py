"""Проверка сбоев «для жюри» так, как их запускает клиент: заказ с заголовком X-Demo-Scenario.

Для каждого сценария проверяем итоговый статус, ключевые события в журнале оркестратора,
число броней у поставщиков и вердикт независимого аудитора. Все заказы идут одновременно —
заодно видно, что сбой срабатывает только на своём заказе.

    .venv/bin/python scripts/jury_check.py                       # локально (http://localhost:8080)
    .venv/bin/python scripts/jury_check.py https://localhost.kuniman.me
"""
from __future__ import annotations

import concurrent.futures as cf
import sys
import time
import uuid

import httpx

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080").rstrip("/")
c = httpx.Client(base_url=BASE, timeout=30)
FINAL = {"CONFIRMED", "CANCELLED", "REQUIRES_ATTENTION"}

# сценарий → (ожидаемый статус, события, которые обязаны быть в журнале, решение клиента по замене)
EXPECT = {
    "happy": ("CONFIRMED", [], None),
    "hotel_reject_ask": ("CONFIRMED", ["STEP_FAILED", "ALTERNATIVES_FOUND", "AWAITING_CUSTOMER", "HOTEL_REPLACED"], True),
    "hotel_reject_no_alt": ("CANCELLED", ["STEP_FAILED", "ALTERNATIVES_EMPTY", "COMPENSATION_STARTED"], None),
    "airline_timeout_booked": ("CONFIRMED", ["STEP_UNKNOWN", "STATUS_QUERY", "STATUS_RESOLVED"], None),
    "transfer_503": ("CONFIRMED", ["STEP_UNKNOWN", "STATUS_NOT_FOUND"], None),
    "worker_crash": ("CONFIRMED", ["WORKER_CRASHED", "WORKER_TAKEOVER", "RECOVERY", "STATUS_RESOLVED"], None),
    "cancel_fail": ("REQUIRES_ATTENTION", ["COMPENSATION_RETRY", "COMPENSATION_FAILED", "REQUIRES_ATTENTION"], None),
}


def body() -> dict:
    trip = {"from": "OMS", "to": "AER", "date_from": "2026-12-12", "date_to": "2026-12-19", "travelers": 1}
    cat = c.get("/api/catalog/search", params=trip).raise_for_status().json()
    return {"trip": trip, "flight_id": cat["flights"][0]["id"], "hotel_id": cat["hotels"][0]["id"],
            "transfer_id": cat["transfers"][0]["id"], "insurance_id": None,
            "strategy": "HOLD_THEN_CONFIRM", "replacement_policy": "ASK"}


def run(code: str) -> tuple[str, bool, str]:
    want_status, want_events, accept = EXPECT[code]
    key = f"jury-check-{code}-{uuid.uuid4()}"
    headers = {"Idempotency-Key": key} | ({} if code == "happy" else {"X-Demo-Scenario": code})
    b = body()
    oid = c.post("/api/orders", json=b, headers=headers).raise_for_status().json()["order_id"]
    # повторное нажатие «Оплатить» с тем же ключом: тот же заказ, сбой второй раз не вбрасывается
    again = c.post("/api/orders", json=b, headers=headers).raise_for_status().json()
    problems = [] if again["order_id"] == oid and again["replayed"] else ["повтор создал второй заказ"]
    deadline = time.time() + 120
    o = {}
    while time.time() < deadline:
        o = c.get(f"/api/orders/{oid}").json()
        if o["status"] == "AWAITING_CUSTOMER" and accept is not None:
            c.post(f"/api/orders/{oid}/decision", json={"accept": accept})
        if o["status"] in FINAL:
            break
        time.sleep(1)
    events = []
    for _ in range(20):           # ждём вердикт аудитора (он проверяет заказ через пару секунд после финала)
        events = c.get(f"/api/orders/{oid}/events").json()
        if any(e["type"] in ("AUDIT_PASSED", "AUDIT_FAILED") for e in events):
            break
        time.sleep(1)
    types = {e["type"] for e in events}
    if o.get("status") != want_status:
        problems.append(f"статус {o.get('status')}, ожидали {want_status}")
    problems += [f"нет события {t}" for t in want_events if t not in types]
    if code != "happy" and "SCENARIO_ATTACHED" not in types:
        problems.append("сбой не привязан к заказу")
    if code == "cancel_fail":
        pay = next(s for s in o["steps"] if s["type"] == "PAYMENT")
        if pay["status"] != "CONFIRMED":
            problems.append("блокировка снята раньше решения оператора")
    ledger = c.get("/sim/ledger", params={"order_ref": oid}).json()
    per = {}
    for bk in ledger["bookings"]:
        per[bk["supplier"]] = per.get(bk["supplier"], 0) + 1
    if any(n > 1 for s, n in per.items() if s != "hotel" or code != "hotel_reject_ask"):
        problems.append(f"дубли броней: {per}")
    audit = next((e for e in reversed(events) if e["type"].startswith("AUDIT_")), None)
    if not audit or audit["type"] != "AUDIT_PASSED":
        problems.append(f"аудитор: {audit['message'] if audit else 'нет вердикта'}")
    summary = f"{o.get('status')}, броней {per}, " + (audit["message"][:70] if audit else "")
    return code, not problems, "; ".join(problems) or summary


if __name__ == "__main__":
    print(f"Стенд: {BASE}")
    with cf.ThreadPoolExecutor(len(EXPECT)) as ex:
        results = list(ex.map(run, EXPECT))
    for code, ok, info in results:
        print(f"{'✅' if ok else '❌'} {code:24s} {info}")
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)
