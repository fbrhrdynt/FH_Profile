import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, field_validator, model_validator

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _hex(v: str) -> str:
    if not HEX.match(v):
        raise ValueError("Warna harus berformat #RRGGBB.")
    return v.upper()


Hex = Annotated[str, AfterValidator(_hex)]


def luminance(color: str) -> float:
    def channel(v: int) -> float:
        c = v / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(int(color[i : i + 2], 16)) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class Preset(BaseModel):
    label: str
    bg: str
    ink: str
    muted: str
    primary: str
    accent: str
    accent2: str
    accent3: str


PRESETS = {
    "label": Preset(
        label="Label", bg="#F6F5FE", ink="#17153B", muted="#56547C",
        primary="#2F2DAA", accent="#FFC93C", accent2="#FF9DBD", accent3="#8EE0B4",
    ),
    "pasar": Preset(
        label="Pasar", bg="#F3F8F3", ink="#12291F", muted="#47614F",
        primary="#0E5F43", accent="#FFB545", accent2="#FFA58F", accent3="#A9D8F5",
    ),
    "senja": Preset(
        label="Senja", bg="#FCF5F6", ink="#33122B", muted="#6E4A63",
        primary="#8A1F5C", accent="#FFC861", accent2="#C9B6FF", accent3="#9FDFD0",
    ),
}  # fmt: skip


class Theme(BaseModel):
    preset: Literal["label", "pasar", "senja"] = "label"
    primary: Hex = "#2F2DAA"
    accent: Hex = "#FFC93C"
    accent2: Hex = "#FF9DBD"
    accent3: Hex = "#8EE0B4"
    bg: Hex = "#F6F5FE"

    def on(self, color: str) -> str:
        ink = PRESETS[self.preset].ink
        return "#FFFFFF" if contrast("#FFFFFF", color) >= contrast(ink, color) else ink

    @model_validator(mode="after")
    def readable(self) -> "Theme":
        p = PRESETS[self.preset]
        pairs = {
            "teks di atas latar": (p.ink, self.bg),
            "teks keterangan di atas latar": (p.muted, self.bg),
            "warna utama di atas latar": (self.primary, self.bg),
            "teks tombol di atas warna utama": (self.on(self.primary), self.primary),
            "teks di atas aksen 1": (p.ink, self.accent),
            "teks di atas aksen 2": (p.ink, self.accent2),
            "teks di atas aksen 3": (p.ink, self.accent3),
        }
        for label, (a, b) in pairs.items():
            if contrast(a, b) < 4.5:
                raise ValueError(f"Kontras {label} hanya {contrast(a, b):.1f}:1. Minimal 4,5:1 supaya terbaca.")
        return self


class ThemeHistory(BaseModel):
    items: list[Theme] = []


class Store(BaseModel):
    name: str = Field("LABEL 01", min_length=1, max_length=60)
    email: str = Field("", max_length=200)
    whatsapp: str = Field("", max_length=20, pattern=r"^(62\d{8,13})?$")
    instagram: str = Field("", max_length=60, pattern=r"^[A-Za-z0-9_.]*$")
    tiktok: str = Field("", max_length=60, pattern=r"^[A-Za-z0-9_.]*$")
    announcement_id: str = Field("", max_length=160)
    announcement_en: str = Field("", max_length=160)
    closed: bool = False
    sample_mode: bool = True


ZONES = ("jawa", "sumatera", "bali-nusra", "kalimantan", "sulawesi", "maluku-papua")


class Zone(BaseModel):
    price_per_kg: int = Field(ge=0, le=1_000_000)
    days: str = Field(max_length=20)


class Shipping(BaseModel):
    service: str = Field("Reguler", max_length=60)
    zones: dict[str, Zone] = {
        "jawa": Zone(price_per_kg=15000, days="2-3"),
        "sumatera": Zone(price_per_kg=30000, days="3-5"),
        "bali-nusra": Zone(price_per_kg=28000, days="3-5"),
        "kalimantan": Zone(price_per_kg=38000, days="4-6"),
        "sulawesi": Zone(price_per_kg=40000, days="4-6"),
        "maluku-papua": Zone(price_per_kg=75000, days="6-10"),
    }
    free_min_spend: int = Field(0, ge=0)
    free_max_subsidy: int = Field(0, ge=0)


class Payments(BaseModel):
    transfer_enabled: bool = True
    transfer_hours: int = Field(24, ge=1, le=72)
    unique_code: bool = True
    tax_percent: int = Field(0, ge=0, le=20)  # prices already include it


COURIERS = {
    "jne": "JNE", "jnt": "J&T Express", "sicepat": "SiCepat", "pos": "POS Indonesia", "tiki": "TIKI",
    "ide": "ID Express", "sap": "SAP Express", "lion": "Lion Parcel", "wahana": "Wahana",
    "spx": "SPX", "rex": "Royal Express Asia", "sentral": "Sentral Cargo",
}  # fmt: skip
TRACKABLE = ("jne", "sap", "jnt", "tiki", "wahana", "pos", "lion", "spx")


class Courier(BaseModel):
    """RajaOngkir by Komerce. The key is stored encrypted and only its last four characters are shown."""

    enabled: bool = False
    api_key_enc: str = ""
    api_key_hint: str = ""
    origin_id: int = 0
    origin_label: str = ""
    couriers: list[str] = ["jne", "jnt", "sicepat"]

    @field_validator("couriers")
    @classmethod
    def known(cls, v: list[str]) -> list[str]:
        return [c for c in COURIERS if c in v]

    @property
    def ready(self) -> bool:
        return bool(self.enabled and self.api_key_enc and self.origin_id and self.couriers)


class Page(BaseModel):
    id: str = Field("", max_length=20000)
    en: str = Field("", max_length=20000)


PAGES = ("pengiriman", "retur", "syarat", "privasi")


class Pages(BaseModel):
    pengiriman: Page = Page()
    retur: Page = Page()
    syarat: Page = Page()
    privasi: Page = Page()
