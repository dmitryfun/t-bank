"""Живой канал: PostgreSQL LISTEN/NOTIFY → API → WebSocket → браузер.

Как это работает:
1. На таблицах журнала (order_events оркестратора и sim_requests поставщиков) стоят триггеры.
   Каждая вставленная строка сразу публикуется в канал `ttrips_live` (pg_notify) —
   в той же транзакции, что и сама запись: событие уходит, только если транзакция зафиксирована.
2. API держит одно соединение с `LISTEN ttrips_live` и раздаёт каждое уведомление всем
   подключённым браузерам по WebSocket (с учётом подписки: весь поток или один заказ).
3. Воркеры, аудитор и имитаторы ничего не знают о браузерах: они просто пишут в БД.

Почему так, а не опрос сервера раз в N мс: браузер узнаёт о событии за миллисекунды,
сервер не тратит запросы впустую, а несколько процессов-писателей (2 воркера, аудитор,
имитаторы) сводятся в один поток без отдельного брокера сообщений.
"""
from __future__ import annotations

import asyncio
import json
import os
import uuid
from dataclasses import dataclass, field

import psycopg
from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy import text

from .db import engine

CHANNEL = "ttrips_live"

TRIGGER_SQL = f"""
CREATE OR REPLACE FUNCTION ttrips_notify() RETURNS trigger AS $$
DECLARE p text;
BEGIN
  p := json_build_object('kind', TG_ARGV[0], 'row', row_to_json(NEW))::text;
  IF octet_length(p) > 7800 THEN
    p := json_build_object('kind', TG_ARGV[0], 'id', NEW.id)::text;
  END IF;
  PERFORM pg_notify('{CHANNEL}', p);
  RETURN NEW;
END $$ LANGUAGE plpgsql;
"""


def install_triggers() -> list[str]:
    """Создать триггеры (идемпотентно). Таблицу sim_requests создаёт имитатор, она может появиться позже."""
    done = []
    with engine.begin() as c:
        c.execute(text("SELECT pg_advisory_xact_lock(4244)"))
        c.execute(text(TRIGGER_SQL))
        for table, kind in (("order_events", "event"), ("sim_requests", "supplier")):
            exists = c.scalar(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": table})
            if not exists:
                continue
            c.execute(text(f"DROP TRIGGER IF EXISTS {table}_live ON {table}"))
            c.execute(text(f"CREATE TRIGGER {table}_live AFTER INSERT ON {table} "
                           f"FOR EACH ROW EXECUTE FUNCTION ttrips_notify('{kind}')"))
            done.append(table)
    return done


# ------------------------------------------------------------------ подписчики

@dataclass(eq=False)
class Client:
    ws: WebSocket
    order: str | None = None          # None = весь поток системы
    queue: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=2000))


class Hub:
    def __init__(self) -> None:
        self.clients: set[Client] = set()
        self.connected_db = False
        self.delivered = 0

    def publish(self, msg: dict) -> None:
        order = msg.get("order_id")
        for c in list(self.clients):
            if c.order and c.order != order:
                continue
            try:
                c.queue.put_nowait(msg)
            except asyncio.QueueFull:
                pass  # медленный клиент: пропускаем, он догонит по REST


hub = Hub()


def _normalize(kind: str, row: dict) -> dict:
    """Привести строку из триггера к формату REST API, чтобы фронт обрабатывал их одинаково."""
    if kind == "event":
        return {"kind": "event", "order_id": row.get("order_id"), "data": {
            "id": row["id"], "order_id": row.get("order_id"), "step_id": row.get("step_id"),
            "step_type": row.get("step_type"), "type": row["type"], "level": row.get("level", "info"),
            "message": row.get("message", ""), "actor": row.get("actor", ""), "payload": row.get("payload") or {},
            "created_at": row.get("created_at"),
        }}
    return {"kind": "supplier", "order_id": row.get("order_ref"), "data": {
        "id": row["id"], "supplier": row.get("supplier"), "op": row.get("op"),
        "idempotency_key": row.get("idem_key"), "order_ref": row.get("order_ref"),
        "booking_id": row.get("booking_id"), "mode": row.get("mode"), "http_status": row.get("http_status"),
        "note": row.get("note", ""), "created_at": row.get("created_at"),
    }}


def _fetch_row(kind: str, rid: int) -> dict | None:
    table = "order_events" if kind == "event" else "sim_requests"
    with engine.connect() as c:
        r = c.execute(text(f"SELECT row_to_json(t) FROM {table} t WHERE id = :id"), {"id": rid}).scalar()
    return r


async def listen_forever() -> None:
    """Одно соединение LISTEN на весь процесс API; при обрыве переподключаемся."""
    url = os.getenv("DATABASE_URL", "").replace("postgresql+psycopg://", "postgresql://")
    while True:
        try:
            await asyncio.to_thread(install_triggers)
            async with await psycopg.AsyncConnection.connect(url, autocommit=True) as conn:
                await conn.execute(f"LISTEN {CHANNEL}")
                hub.connected_db = True
                retrigger = asyncio.create_task(_ensure_sim_trigger())
                try:
                    async for n in conn.notifies():
                        try:
                            m = json.loads(n.payload)
                            row = m.get("row")
                            if row is None:
                                row = await asyncio.to_thread(_fetch_row, m["kind"], m["id"])
                                if row is None:
                                    continue
                            hub.publish(_normalize(m["kind"], row))
                            hub.delivered += 1
                        except Exception:  # noqa: BLE001  одно битое уведомление не должно ронять канал
                            continue
                finally:
                    retrigger.cancel()
        except Exception:  # noqa: BLE001
            hub.connected_db = False
            await asyncio.sleep(2)


async def _ensure_sim_trigger() -> None:
    """Имитатор мог создать таблицу sim_requests позже API: досоздаём триггер, когда она появится."""
    for _ in range(60):
        done = await asyncio.to_thread(install_triggers)
        if "sim_requests" in done:
            return
        await asyncio.sleep(2)


async def serve(ws: WebSocket, order: str | None) -> None:
    await ws.accept()
    if order:
        try:
            order = str(uuid.UUID(order))
        except ValueError:
            await ws.close(code=4404)
            return
    client = Client(ws=ws, order=order)
    hub.clients.add(client)
    await ws.send_json({"kind": "hello", "order": order, "db": hub.connected_db})

    async def pump() -> None:
        while True:
            msg = await client.queue.get()
            await ws.send_json(msg)

    async def keepalive() -> None:
        while True:
            await asyncio.sleep(15)
            await ws.send_json({"kind": "ping"})

    tasks = [asyncio.create_task(pump()), asyncio.create_task(keepalive())]
    try:
        while True:
            await ws.receive_text()   # входящие сообщения не нужны, ждём закрытия
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001
        pass
    finally:
        for t in tasks:
            t.cancel()
        hub.clients.discard(client)
