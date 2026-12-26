"""Shipping prices: RajaOngkir when it is set up, the shop's own flat rates otherwise."""

import re
from dataclasses import asdict, dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ratelimit import RateLimit
from app.core.security import decrypt
from app.db import now
from app.modules.settings.schemas import COURIERS, TRACKABLE, Courier, Shipping
from app.modules.settings.service import load
from app.modules.shipping import rajaongkir
from app.modules.shipping.models import CourierCache, Place
from app.modules.shipping.rajaongkir import CourierError

PROVINCES = {
    "jawa": ["Banten", "DKI Jakarta", "Jawa Barat", "Jawa Tengah", "DI Yogyakarta", "Jawa Timur"],
    "sumatera": [
        "Aceh", "Sumatera Utara", "Sumatera Barat", "Riau", "Kepulauan Riau", "Jambi", "Bengkulu",
        "Sumatera Selatan", "Kepulauan Bangka Belitung", "Lampung",
    ],
    "bali-nusra": ["Bali", "Nusa Tenggara Barat", "Nusa Tenggara Timur"],
    "kalimantan": [
        "Kalimantan Barat", "Kalimantan Tengah", "Kalimantan Selatan", "Kalimantan Timur", "Kalimantan Utara",
    ],
    "sulawesi": [
        "Sulawesi Utara", "Gorontalo", "Sulawesi Tengah", "Sulawesi Barat", "Sulawesi Selatan", "Sulawesi Tenggara",
    ],
    "maluku-papua": [
        "Maluku", "Maluku Utara", "Papua", "Papua Barat", "Papua Barat Daya", "Papua Selatan", "Papua Tengah",
        "Papua Pegunungan",
    ],
}  # fmt: skip
ZONE_OF = {p: zone for zone, names in PROVINCES.items() for p in names}
# RajaOngkir spells a few provinces differently.
ALIASES = {"nanggroe aceh darussalam": "Aceh", "bangka belitung": "Kepulauan Bangka Belitung"}
BY_NAME = {p.lower(): p for p in ZONE_OF} | ALIASES

SEARCH_LIFETIME = timedelta(days=30)
COST_LIFETIME = timedelta(hours=6)
TRACK_LIFETIME = timedelta(hours=2)
FLAT = "flat"


@dataclass(frozen=True)
class Rate:
    key: str  # what the checkout form sends back: "jne:REG", or "flat"
    courier: str
    code: str
    service: str
    cost: int
    days: str

    @property
    def label(self) -> str:
        return f"{self.courier} {self.service}".strip()


def province_name(raw: str) -> str:
    """ "NUSA TENGGARA BARAT (NTB)" and "Nusa Tenggara Barat" are the same province."""
    return BY_NAME.get(re.sub(r"\s*\(.*?\)", "", raw).strip().lower(), "")


def flat_rate(settings: Shipping, province: str, grams: int) -> list[Rate]:
    zone = settings.zones.get(ZONE_OF.get(province, ""))
    if zone is None:
        return []
    kilos = max(1, -(-grams // 1000))
    return [Rate(FLAT, "", "", settings.service, zone.price_per_kg * kilos, zone.days)]


def automatic_subsidy(settings: Shipping, spend: int, cost: int) -> int:
    if settings.free_min_spend and spend >= settings.free_min_spend:
        return min(cost, settings.free_max_subsidy or cost)
    return 0


async def _cached(db: AsyncSession, key: str) -> Any:
    q = select(CourierCache.payload).where(CourierCache.key == key, CourierCache.expires_at > now())
    return await db.scalar(q)


async def _keep(db: AsyncSession, key: str, payload: Any, lifetime: timedelta) -> None:
    q = insert(CourierCache).values(key=key, payload=payload, expires_at=now() + lifetime)
    await db.execute(
        q.on_conflict_do_update(
            index_elements=["key"], set_={"payload": q.excluded.payload, "expires_at": q.excluded.expires_at}
        )
    )
    await db.commit()


def _day() -> int:
    return int(now().timestamp()) // 86400 * 86400


async def _count(db: AsyncSession) -> None:
    q = insert(RateLimit).values(key="rajaongkir", window_start=_day(), count=1)
    more = {"count": RateLimit.count + 1}
    await db.execute(q.on_conflict_do_update(index_elements=["key", "window_start"], set_=more))
    await db.commit()


async def calls_today(db: AsyncSession) -> int:
    q = select(RateLimit.count).where(RateLimit.key == "rajaongkir", RateLimit.window_start == _day())
    return await db.scalar(q) or 0


async def find_places(db: AsyncSession, text: str) -> list[Place]:
    """Search answers are kept for a month: districts do not move and every request counts against the plan."""
    text = re.sub(r"[^\w\s.-]", " ", text).strip().lower()[:60]
    if len(text) < 3:
        return []
    name = f"search:{text}"
    ids = await _cached(db, name)
    if ids is None:
        api_key = decrypt((await load(db, Courier)).api_key_enc)
        await _count(db)
        try:
            rows = await rajaongkir.search(api_key, text)
        except CourierError as e:
            if e.reason != "empty":
                raise
            rows = []
        for r in rows:
            values = {
                "label": str(r.get("label", "")),
                "province": str(r.get("province_name", "")),
                "city": str(r.get("city_name", "")).title(),
                "district": str(r.get("district_name", "")).title(),
                "subdistrict": str(r.get("subdistrict_name", "")).title(),
                "zip_code": str(r.get("zip_code", "")),
            }
            q = insert(Place).values(id=int(r["id"]), **values)
            await db.execute(q.on_conflict_do_update(index_elements=["id"], set_=values))
        ids = [int(r["id"]) for r in rows]
        await _keep(db, name, ids, SEARCH_LIFETIME)
    found = {p.id: p for p in await db.scalars(select(Place).where(Place.id.in_(ids)))}
    return [found[i] for i in ids if i in found]


async def options(db: AsyncSession, province: str, place_id: int, grams: int) -> list[Rate]:
    """Cheapest first. Falls back to flat rates when the API is off, down or out of quota.

    May call the API, so never use it inside a transaction that holds locks."""
    flat = flat_rate(await load(db, Shipping), province, grams)
    courier = await load(db, Courier)
    if not courier.ready or not place_id:
        return flat
    weight = max(1, -(-grams // 100)) * 100
    name = f"cost:{courier.origin_id}:{place_id}:{weight}:{','.join(courier.couriers)}"
    rows = await _cached(db, name)
    if rows is None:
        await _count(db)
        try:
            services = await rajaongkir.cost(
                decrypt(courier.api_key_enc), courier.origin_id, place_id, weight, courier.couriers
            )
        except CourierError:
            return flat
        rows = [asdict(s) for s in services]
        await _keep(db, name, rows, COST_LIFETIME)
    rates = {
        f"{r['code']}:{r['service']}": Rate(
            f"{r['code']}:{r['service']}",
            COURIERS.get(r["code"], r["name"])[:40],
            r["code"],
            r["service"],
            r["cost"],
            r["days"],
        )
        for r in sorted(rows, key=lambda r: -r["cost"])
    }
    return sorted(rates.values(), key=lambda r: r.cost) or flat


async def tracking(db: AsyncSession, courier_code: str, awb: str, phone: str) -> dict[str, Any] | None:
    settings = await load(db, Courier)
    if not settings.api_key_enc or courier_code not in TRACKABLE:
        return None
    name = f"track:{courier_code}:{awb}"
    found = await _cached(db, name)
    if found is None:
        await _count(db)
        try:
            found = await rajaongkir.track(decrypt(settings.api_key_enc), awb, courier_code, phone)
        except CourierError:
            return None
        await _keep(db, name, found, TRACK_LIFETIME)
    return dict(found)
