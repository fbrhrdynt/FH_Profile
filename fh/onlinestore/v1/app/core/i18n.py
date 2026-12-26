"""Interface text. Message ids are the Indonesian text itself; other languages have a .po file."""

from collections.abc import Callable
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from babel.dates import format_datetime
from babel.messages.pofile import read_po

LOCALES = ("id", "en")
DEFAULT = "id"
DIR = Path(__file__).resolve().parents[1] / "locales"
ZONE = ZoneInfo("Asia/Jakarta")

Gettext = Callable[..., str]


@lru_cache
def catalog(locale: str) -> dict[str, str]:
    if locale == DEFAULT:
        return {}
    with (DIR / locale / "messages.po").open("rb") as f:
        return {str(m.id): str(m.string) for m in read_po(f, locale=locale) if m.id and m.string}


def translator(locale: str) -> Gettext:
    messages = catalog(locale)

    def gettext(message: str, **params: object) -> str:
        text = messages.get(message, message)
        return text % params if params else text

    return gettext


def pick_locale(cookie: str | None, accept: str) -> str:
    if cookie in LOCALES:
        return cookie
    for part in accept.split(","):
        code = part.split(";")[0].strip()[:2].lower()
        if code in LOCALES:
            return code
    return DEFAULT


def ago_text(value: datetime) -> str:
    """Admin only, so Indonesian."""
    minutes = int((datetime.now(ZONE) - value).total_seconds()) // 60
    for size, unit in ((1440, "hari"), (60, "jam"), (1, "menit")):
        if minutes >= size:
            return f"{minutes // size} {unit}"
    return "baru saja"


def date_text(value: datetime, locale: str) -> str:
    return format_datetime(value.astimezone(ZONE), "d MMMM y, HH.mm 'WIB'", locale=locale)
