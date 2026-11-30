"""Инвентарь поставщиков: рейсы, гостиницы, трансферы, страховки.

Данные синтетические и детерминированные: один и тот же запрос всегда даёт
одни и те же предложения, поэтому демо воспроизводимо.
"""
from __future__ import annotations

import datetime as dt
import hashlib

CITIES = {
    "OMS": "Омск",
    "AER": "Сочи",
    "MOW": "Москва",
    "LED": "Санкт-Петербург",
    "KZN": "Казань",
    "KGD": "Калининград",
}

AIRLINES = [
    ("Аэро Сибирь", "AS"),
    ("ЮгАвиа", "UG"),
    ("Северный ветер", "SV"),
]

# название, звёзды, цена за ночь, рейтинг, район
HOTELS: dict[str, list[tuple[str, int, int, float, str]]] = {
    "AER": [
        ("Морской бриз", 4, 5400, 8.9, "Центр, 300 м до моря"),
        ("Олимп Резорт", 5, 9800, 9.3, "Имеретинская низменность"),
        ("Горизонт", 3, 3900, 8.1, "Хоста"),
        ("Магнолия", 4, 6100, 8.7, "Центр, набережная"),
        ("Пальмира", 4, 5800, 8.6, "Адлер, 150 м до моря"),
    ],
    "MOW": [
        ("Тверская Плаза", 4, 7900, 8.8, "Тверская"),
        ("Арбат Хаус", 3, 5200, 8.4, "Арбат"),
        ("Сити Тауэр", 5, 14500, 9.4, "Москва-Сити"),
        ("Замоскворечье", 4, 7300, 8.9, "Замоскворечье"),
    ],
    "LED": [
        ("Невский берег", 4, 6800, 9.0, "Невский проспект"),
        ("Белые ночи", 3, 4600, 8.3, "Васильевский остров"),
        ("Гранд Нева", 5, 12900, 9.5, "Дворцовая набережная"),
        ("Фонтанка", 4, 6400, 8.8, "Набережная Фонтанки"),
    ],
    "KZN": [
        ("Кремлёвская", 4, 5600, 8.9, "У Кремля"),
        ("Баумана 7", 3, 3800, 8.2, "Улица Баумана"),
        ("Казанская Ривьера", 5, 8900, 9.1, "Набережная Казанки"),
    ],
    "KGD": [
        ("Балтика", 4, 5200, 8.7, "Центр"),
        ("Рыбная деревня", 3, 4100, 8.5, "Остров Октябрьский"),
        ("Янтарный берег", 4, 6300, 8.9, "Светлогорск"),
    ],
    "OMS": [
        ("Иртыш", 4, 4900, 8.5, "Центр"),
        ("Омская крепость", 3, 3500, 8.0, "Любинский проспект"),
    ],
}

TRANSFERS = [
    ("TR-ECO", "Эконом", "Седан, до 3 пассажиров", 1800),
    ("TR-COMF", "Комфорт", "Бизнес-седан, встреча с табличкой", 2900),
    ("TR-VAN", "Минивэн", "До 7 пассажиров, место для багажа", 4200),
]

INSURANCES = [
    ("IN-BASE", "Базовая", "Медпомощь до 1 млн ₽", 900),
    ("IN-PLUS", "Расширенная", "Медпомощь до 3 млн ₽, отмена поездки, багаж", 2100),
]


def _seed(*parts: object) -> int:
    raw = "|".join(str(p) for p in parts).encode()
    return int(hashlib.sha256(raw).hexdigest()[:8], 16)


def nights(date_from: str, date_to: str) -> int:
    d1 = dt.date.fromisoformat(date_from)
    d2 = dt.date.fromisoformat(date_to)
    return max(1, (d2 - d1).days)


def flights(frm: str, to: str, date_from: str, date_to: str, travelers: int) -> list[dict]:
    out = []
    for i, (name, code) in enumerate(AIRLINES):
        s = _seed(frm, to, date_from, code)
        dep_h = 6 + (s % 14)
        dep_m = (s // 7) % 4 * 15
        dur = 150 + (s % 5) * 25 + (_seed(frm, to) % 3) * 40
        base = 9800 + (s % 9) * 900 + i * 650
        price = base * travelers
        out.append({
            "id": f"FL-{code}-{frm}-{to}",
            "supplier": "airline",
            "kind": "FLIGHT",
            "title": f"{name}, рейс {code}-{100 + s % 800}",
            "subtitle": f"{CITIES.get(frm, frm)} → {CITIES.get(to, to)} и обратно",
            "airline": name,
            "flight_no": f"{code}-{100 + s % 800}",
            "depart": f"{dep_h:02d}:{dep_m:02d}",
            "duration_min": dur,
            "baggage": i != 1,
            "price": price,
            "date_from": date_from,
            "date_to": date_to,
            "travelers": travelers,
            "from": frm,
            "to": to,
        })
    return out


def hotels(city: str, date_from: str, date_to: str, travelers: int) -> list[dict]:
    n = nights(date_from, date_to)
    rooms = max(1, (travelers + 1) // 2)
    out = []
    for i, (name, stars, per_night, rating, area) in enumerate(HOTELS.get(city, [])):
        out.append({
            "id": f"HT-{city}-{i}",
            "supplier": "hotel",
            "kind": "HOTEL",
            "title": f"{name} {'★' * stars}",
            "subtitle": area,
            "name": name,
            "stars": stars,
            "rating": rating,
            "nights": n,
            "rooms": rooms,
            "price_per_night": per_night,
            "price": per_night * n * rooms,
            "city": city,
            "date_from": date_from,
            "date_to": date_to,
        })
    return out


def transfers(city: str, travelers: int) -> list[dict]:
    return [
        {
            "id": f"{tid}-{city}",
            "supplier": "transfer",
            "kind": "TRANSFER",
            "title": f"Трансфер «{name}»",
            "subtitle": desc,
            "price": price * 2,  # туда и обратно
            "city": city,
        }
        for tid, name, desc, price in TRANSFERS
    ]


def insurances(travelers: int, date_from: str, date_to: str) -> list[dict]:
    n = nights(date_from, date_to)
    return [
        {
            "id": iid,
            "supplier": "insurance",
            "kind": "INSURANCE",
            "title": f"Страховка «{name}»",
            "subtitle": desc,
            "price": int(price * travelers * max(1, n) / 7 + 300),
        }
        for iid, name, desc, price in INSURANCES
    ]


def search(frm: str, to: str, date_from: str, date_to: str, travelers: int) -> dict:
    return {
        "flights": flights(frm, to, date_from, date_to, travelers),
        "hotels": hotels(to, date_from, date_to, travelers),
        "transfers": transfers(to, travelers),
        "insurances": insurances(travelers, date_from, date_to),
    }
