"""RajaOngkir by Komerce, shipping cost API (https://rajaongkir.com/docs, read 2026-12-26).

Only talks to the API and reshapes its answers. Caching lives in `service`."""

import logging
from dataclasses import dataclass
from typing import Any

import httpx

log = logging.getLogger("onlinestore.rajaongkir")
BASE = "https://rajaongkir.komerce.id/api/v1/"
TIMEOUT = httpx.Timeout(8.0, connect=4.0)


class CourierError(Exception):
    """`reason` is one of: key, quota, down, empty."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Service:
    code: str
    name: str
    service: str
    description: str
    cost: int
    days: str


def client(key: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=BASE, headers={"key": key}, timeout=TIMEOUT)


async def _call(key: str, method: str, path: str, **k: Any) -> Any:
    try:
        async with client(key) as c:
            r = await c.request(method, path, **k)
        body = r.json()
    except (httpx.HTTPError, ValueError) as e:
        log.warning("%s failed: %s", path, type(e).__name__)
        raise CourierError("down") from None
    meta = body.get("meta") if isinstance(body, dict) else None
    message = str((meta or {}).get("message", "")).lower()
    # An unknown key is answered with 400, not the documented 401 (seen 2026-12-26).
    if r.status_code in (401, 403) or "api key" in message:
        raise CourierError("key")
    if r.status_code == 429:
        raise CourierError("quota")
    if r.status_code in (400, 404, 422):
        # The API also answers 400 when no courier serves the route.
        raise CourierError("empty")
    if r.status_code != 200 or not isinstance(body, dict):
        log.warning("%s answered %s", path, r.status_code)
        raise CourierError("down")
    return body.get("data")


async def search(key: str, text: str, limit: int = 12) -> list[dict[str, Any]]:
    data = await _call(
        key, "GET", "destination/domestic-destination", params={"search": text, "limit": limit, "offset": 0}
    )
    return [row for row in data or [] if isinstance(row, dict) and "id" in row]


async def cost(key: str, origin: int, destination: int, grams: int, couriers: list[str]) -> list[Service]:
    form = {"origin": origin, "destination": destination, "weight": max(1, grams), "courier": ":".join(couriers)}
    data = await _call(key, "POST", "calculate/domestic-cost", data=form | {"price": "lowest"})
    out = []
    for row in data or []:
        price = row.get("cost")
        if not isinstance(price, int | float) or price <= 0:
            continue  # some couriers list a service they do not run on this route with cost 0
        days = str(row.get("etd") or "").lower().replace("day", "").replace("hari", "").strip(" s-")
        out.append(
            Service(
                code=str(row.get("code", "")),
                name=str(row.get("name", "")),
                service=str(row.get("service", "")),
                description=str(row.get("description", "")),
                cost=int(price),
                days=days,
            )
        )
    return out


async def track(key: str, awb: str, courier: str, phone: str) -> dict[str, Any]:
    params = {"awb": awb, "courier": courier, "last_phone_number": phone[-5:]}
    data = await _call(key, "POST", "track/waybill", params=params)
    if not isinstance(data, dict):
        raise CourierError("empty")
    status = data.get("delivery_status") or {}
    summary = data.get("summary") or {}
    events = [
        {
            "at": f"{m.get('manifest_date', '')} {m.get('manifest_time', '')}".strip(),
            "text": str(m.get("manifest_description", "")),
            "city": str(m.get("city_name", "")),
        }
        for m in data.get("manifest") or []
    ]
    # Names and addresses in the answer are dropped: the page needs only the journey.
    return {
        "delivered": bool(data.get("delivered")),
        "status": str(status.get("status") or summary.get("status") or ""),
        "events": sorted(events, key=lambda e: e["at"], reverse=True),
    }
