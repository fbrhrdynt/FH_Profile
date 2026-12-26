import hashlib

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.settings.models import Setting
from app.modules.settings.schemas import PRESETS, Pages, Payments, Shipping, Store, Theme

GROUPS: dict[type[BaseModel], str] = {
    Store: "store",
    Theme: "theme",
    Shipping: "shipping",
    Payments: "payments",
    Pages: "pages",
}


async def load[T: BaseModel](db: AsyncSession, model: type[T]) -> T:
    rows = await db.execute(select(Setting.key, Setting.value).where(Setting.group == GROUPS[model]))
    return model.model_validate({k: v for k, v in rows})


async def save(db: AsyncSession, value: BaseModel) -> None:
    for key, item in value.model_dump(mode="json").items():
        q = insert(Setting).values(group=GROUPS[type(value)], key=key, value=item)
        await db.execute(
            q.on_conflict_do_update(
                index_elements=["group", "key"], set_={"value": q.excluded.value, "updated_at": func.now()}
            )
        )


def theme_css(theme: Theme) -> str:
    p = PRESETS[theme.preset]
    tokens = {
        "bg": theme.bg,
        "surface": "#FFFFFF",
        "ink": p.ink,
        "muted": p.muted,
        "primary": theme.primary,
        "on-primary": theme.on(theme.primary),
        "accent": theme.accent,
        "on-accent": theme.on(theme.accent),
        "line": "#D8DBE2",
        "success": "#1F7A4D",
        "danger": "#B3261E",
    }
    return ":root{" + "".join(f"--c-{k}:{v};" for k, v in tokens.items()) + "}"


def theme_version(theme: Theme) -> str:
    return hashlib.sha256(theme_css(theme).encode()).hexdigest()[:10]
