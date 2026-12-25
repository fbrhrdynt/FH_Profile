"""Flat rates per zone. A courier aggregator can replace `quote` once the shop has an account."""

from dataclasses import dataclass

from app.modules.settings.schemas import Shipping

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


@dataclass(frozen=True)
class Rate:
    service: str
    cost: int
    days: str


def quote(settings: Shipping, province: str, grams: int) -> Rate | None:
    zone = settings.zones.get(ZONE_OF.get(province, ""))
    if zone is None:
        return None
    kilos = max(1, -(-grams // 1000))
    return Rate(settings.service, zone.price_per_kg * kilos, zone.days)


def automatic_subsidy(settings: Shipping, spend: int, cost: int) -> int:
    if settings.free_min_spend and spend >= settings.free_min_spend:
        return min(cost, settings.free_max_subsidy or cost)
    return 0
