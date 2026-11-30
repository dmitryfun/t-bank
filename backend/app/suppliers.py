"""HTTP-клиент к поставщикам. Главное правило: любой ответ классифицируется
в одну из трёх категорий, и только «OK» и «REJECT» являются определёнными.

  OK         2xx — бронь/действие точно выполнено
  REJECT     409/422 — поставщик точно отказал, ничего не создано
  AMBIGUOUS  таймаут, обрыв, 5xx — исход НЕИЗВЕСТЕН (бронь могла создаться)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import httpx

from .db import SIM_URL, SUPPLIER_TIMEOUT
from .fsm import ACTION_TYPES, SUPPLIER

ACTION_NAME = {"TICKET_ISSUE": "issue", "CAPTURE": "capture"}
ACTION_DONE = {"TICKET_ISSUE": "ISSUED", "CAPTURE": "CAPTURED"}


@dataclass
class Result:
    kind: str                       # OK | REJECT | AMBIGUOUS | FOUND | NOT_FOUND | ERROR
    ref: str | None = None
    data: dict = field(default_factory=dict)
    error: str | None = None
    http_status: int | None = None
    duration_ms: int = 0


_client = httpx.Client(base_url=SIM_URL, timeout=SUPPLIER_TIMEOUT)


def _classify(fn) -> Result:
    try:
        r = fn()
    except httpx.TimeoutException:
        return Result("AMBIGUOUS", error=f"таймаут {SUPPLIER_TIMEOUT:g} с — ответа нет")
    except httpx.TransportError as e:
        return Result("AMBIGUOUS", error=f"обрыв соединения ({type(e).__name__})")
    ms = int(r.elapsed.total_seconds() * 1000) if r.elapsed else 0
    try:
        data = r.json()
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {"items": data}
    if 200 <= r.status_code < 300:
        return Result("OK", ref=data.get("booking_id"), data=data, http_status=r.status_code, duration_ms=ms)
    if r.status_code in (409, 422):
        return Result("REJECT", data=data, error=data.get("message") or data.get("reason") or "отказ",
                      http_status=r.status_code, duration_ms=ms)
    return Result("AMBIGUOUS", data=data, error=f"HTTP {r.status_code}", http_status=r.status_code, duration_ms=ms)


def execute(step_type: str, idem_key: str, body: dict, target_ref: str | None) -> Result:
    sup = SUPPLIER[step_type]
    headers = {"Idempotency-Key": idem_key}
    if step_type in ACTION_TYPES:
        return _classify(lambda: _client.post(
            f"/{sup}/bookings/{target_ref}/{ACTION_NAME[step_type]}", json=body, headers=headers))
    return _classify(lambda: _client.post(f"/{sup}/bookings", json=body, headers=headers))


def lookup(step_type: str, idem_key: str, target_ref: str | None) -> Result:
    """Запрос статуса: создал ли поставщик бронь по нашему ключу?"""
    sup = SUPPLIER[step_type]
    if step_type in ACTION_TYPES:
        res = _classify(lambda: _client.get(f"/{sup}/bookings/{target_ref}"))
        if res.kind == "OK":
            done = res.data.get("status") == ACTION_DONE[step_type]
            return Result("FOUND" if done else "NOT_FOUND", ref=res.data.get("booking_id"), data=res.data)
        return Result("ERROR", error=res.error)
    res = _classify(lambda: _client.get(f"/{sup}/bookings", params={"idempotency_key": idem_key}))
    if res.kind == "OK":
        return Result("FOUND", ref=res.data.get("booking_id"), data=res.data)
    if res.http_status == 404:
        return Result("NOT_FOUND")
    return Result("ERROR", error=res.error)


def cancel(step_type: str, booking_key: str, cancel_key: str, charge: int = 0, order_ref: str | None = None) -> Result:
    sup = SUPPLIER[step_type]
    return _classify(lambda: _client.post(
        f"/{sup}/bookings/cancel", json={"booking_key": booking_key, "charge": charge, "order_ref": order_ref},
        headers={"Idempotency-Key": cancel_key}))


def alternatives(order_trip: dict, exclude: str, max_price: int, order_ref: str | None = None) -> list[dict]:
    try:
        r = _client.get("/hotel/alternatives", params={"order_ref": order_ref,
            "city": order_trip["to"], "date_from": order_trip["date_from"], "date_to": order_trip["date_to"],
            "travelers": order_trip.get("travelers", 1), "exclude": exclude, "max_price": max_price,
        })
        r.raise_for_status()
        return r.json()
    except (httpx.HTTPError, ValueError):
        return []


def find_by_order(supplier: str, order_ref: str) -> list[dict]:
    try:
        r = _client.get(f"/{supplier}/bookings", params={"order_ref": order_ref})
        r.raise_for_status()
        return r.json()
    except (httpx.HTTPError, ValueError):
        return []


def add_targeted(order_ref: str, rules: list[dict]) -> None:
    _client.post("/sim/targeted", json={"order_ref": order_ref, "rules": rules}, timeout=10).raise_for_status()


def active_bookings(order_refs: list[str]) -> list[dict]:
    r = _client.post("/sim/active-bookings", json={"order_refs": order_refs}, timeout=10)
    r.raise_for_status()
    return r.json()


def search(params: dict) -> dict:
    r = _client.get("/catalog/search", params=params, timeout=10)
    r.raise_for_status()
    return r.json()


def cities() -> list[dict]:
    r = _client.get("/catalog/cities", timeout=10)
    r.raise_for_status()
    return r.json()


def ledger(order_ref: str | None = None) -> dict:
    r = _client.get("/sim/ledger", params={"order_ref": order_ref} if order_ref else {"limit": 100000}, timeout=15)
    r.raise_for_status()
    return r.json()


def all_bookings() -> list[dict]:
    r = _client.get("/sim/all-bookings", timeout=15)
    r.raise_for_status()
    return r.json()


def sim_post(path: str) -> None:
    _client.post(path, timeout=10).raise_for_status()
