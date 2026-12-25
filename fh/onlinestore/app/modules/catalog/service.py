from dataclasses import dataclass

from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models import Category, Media, Product, ProductTranslation, Variant

SORTS = ("baru", "termurah", "termahal")


@dataclass(frozen=True)
class Color:
    key: str
    name: str
    hex: str
    in_stock: bool


def colors(p: Product, locale: str) -> list[Color]:
    out: dict[str, Color] = {}
    for v in p.variants:
        seen = out.get(v.color_key)
        out[v.color_key] = Color(
            v.color_key, v.color(locale), v.color_hex, v.available > 0 or bool(seen and seen.in_stock)
        )
    return list(out.values())


def photos(p: Product, color: str | None) -> list[Media]:
    """Photos of one colour, or the shared ones when that colour has none."""
    images = [m for m in p.media if m.kind == "image"]
    return [m for m in images if m.color_key == color] or [m for m in images if m.color_key is None] or images


def cover(p: Product, color: str | None = None) -> Media | None:
    found = photos(p, color or (p.variants[0].color_key if p.variants else None))
    return found[0] if found else None


def frames(p: Product, color: str) -> list[Media]:
    spin = [m for m in p.media if m.kind == "spin_frame"]
    return [m for m in spin if m.color_key == color] or [m for m in spin if m.color_key is None]


def model(p: Product, color: str) -> Media | None:
    found = [m for m in p.media if m.kind == "model_glb"]
    return next((m for m in found if m.color_key == color), next((m for m in found if m.color_key is None), None))


def price_from(p: Product) -> int:
    return min((v.price for v in p.variants), default=0)


async def categories(db: AsyncSession) -> list[Category]:
    return list(await db.scalars(select(Category).order_by(Category.position)))


async def by_slug(db: AsyncSession, slug: str) -> Product | None:
    return await db.scalar(select(Product).where(Product.slug == slug, Product.status == "active"))


async def featured(db: AsyncSession) -> Product | None:
    q = select(Product).where(Product.status == "active", exists().where(Variant.product_id == Product.id))
    return await db.scalar(q.order_by(Product.featured.desc(), Product.position).limit(1))


async def search(
    db: AsyncSession,
    category: str = "",
    text: str = "",
    size: str = "",
    max_price: int = 0,
    sort: str = "baru",
) -> list[Product]:
    q = select(Product).where(Product.status == "active", exists().where(Variant.product_id == Product.id))
    if category:
        q = q.join(Category, Category.id == Product.category_id).where(Category.slug == category)
    for word in text.split()[:6]:
        like = f"%{word.replace('\\', '').replace('%', '').replace('_', '')}%"
        q = q.where(
            exists().where(
                ProductTranslation.product_id == Product.id,
                or_(
                    ProductTranslation.name.ilike(like),
                    ProductTranslation.description.ilike(like),
                    ProductTranslation.material.ilike(like),
                ),
            )
        )
    if size:
        q = q.where(
            exists().where(
                Variant.product_id == Product.id,
                Variant.size == size,
                Variant.stock_on_hand > Variant.stock_reserved,
            )
        )
    lowest = select(func.min(Variant.price)).where(Variant.product_id == Product.id).scalar_subquery()
    if max_price:
        q = q.where(lowest <= max_price)
    order = {"termurah": lowest.asc(), "termahal": lowest.desc()}.get(sort)
    q = q.order_by(*([order] if order is not None else []), Product.position, Product.created_at.desc())
    return list((await db.scalars(q.limit(120))).unique())


async def sizes(db: AsyncSession) -> list[str]:
    found = set(await db.scalars(select(Variant.size).distinct()))
    return [str(s) for s in ("XS", "S", "M", "L", "XL", "XXL") if s in found]
