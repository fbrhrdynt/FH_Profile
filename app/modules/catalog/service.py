from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import ColumnElement, ScalarSelect, and_, case, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import now
from app.modules.catalog.models import Category, Media, Product, ProductLink, ProductTranslation, Variant
from app.modules.orders.models import Order, OrderItem

SORTS = ("baru", "terlaris", "termurah", "termahal")
SOLD = ("paid", "processing", "shipped", "completed")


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
    return min((v.selling_price for v in p.variants), default=0)


def crossed_from(p: Product) -> int | None:
    """The old price of the cheapest variant, when it has one."""
    cheapest = min(p.variants, key=lambda v: v.selling_price, default=None)
    return cheapest.crossed_price if cheapest else None


def current_price() -> ColumnElement[int]:
    """`Variant.selling_price` for use inside a query."""
    t = func.now()
    live = and_(
        Variant.sale_price.is_not(None),
        or_(Variant.sale_starts_at.is_(None), Variant.sale_starts_at <= t),
        or_(Variant.sale_ends_at.is_(None), Variant.sale_ends_at > t),
    )
    return case((live, Variant.sale_price), else_=Variant.price)


def units_sold() -> ScalarSelect[int]:
    """Units in paid orders over the last 30 days."""
    q = (
        select(func.coalesce(func.sum(OrderItem.qty), 0))
        .join(Order, Order.id == OrderItem.order_id)
        .join(Variant, Variant.id == OrderItem.variant_id)
        .where(Variant.product_id == Product.id, Order.status.in_(SOLD), Order.created_at > now() - timedelta(days=30))
    )
    return q.correlate(Product).scalar_subquery()


async def best_sellers(db: AsyncSession, limit: int = 4) -> list[Product]:
    """Empty until something has really been sold."""
    sold = units_sold()
    q = select(Product).where(Product.status == "active", sold > 0).order_by(sold.desc(), Product.position)
    return list(await db.scalars(q.limit(limit)))


async def related(db: AsyncSession, p: Product, limit: int = 4) -> list[Product]:
    """Hand-picked companions first, then others from the shop."""
    q = (
        select(Product)
        .join(ProductLink, ProductLink.related_id == Product.id)
        .where(ProductLink.product_id == p.id, Product.status == "active")
        .order_by(ProductLink.position)
    )
    found = list(await db.scalars(q.limit(limit)))
    if len(found) < limit:
        seen = {p.id, *(x.id for x in found)}
        rest = [x for x in await search(db) if x.id not in seen]
        rest.sort(key=lambda x: x.category_id == p.category_id)
        found += rest[: limit - len(found)]
    return found


async def color_names(db: AsyncSession) -> list[tuple[str, Variant]]:
    """Every colour on sale, with one variant to show it."""
    q = select(Variant).join(Product, Product.id == Variant.product_id).where(Product.status == "active")
    seen: dict[str, Variant] = {}
    for v in await db.scalars(q.order_by(Product.position, Variant.position)):
        seen.setdefault(v.color_key, v)
    return list(seen.items())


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
    color: str = "",
    in_stock: bool = False,
    min_price: int = 0,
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
    if size or color or in_stock:
        rules: list[ColumnElement[bool]] = [Variant.product_id == Product.id]
        if size:
            rules.append(Variant.size == size)
        if color:
            rules.append(Variant.color_key == color)
        if size or in_stock:
            rules.append(Variant.stock_on_hand > Variant.stock_reserved)
        q = q.where(exists().where(*rules))
    lowest = select(func.min(current_price())).where(Variant.product_id == Product.id).scalar_subquery()
    if min_price:
        q = q.where(lowest >= min_price)
    if max_price:
        q = q.where(lowest <= max_price)
    order = {"termurah": lowest.asc(), "termahal": lowest.desc(), "terlaris": units_sold().desc()}.get(sort)
    q = q.order_by(*([order] if order is not None else []), Product.position, Product.created_at.desc())
    return list((await db.scalars(q.limit(120))).unique())


async def sizes(db: AsyncSession) -> list[str]:
    found = set(await db.scalars(select(Variant.size).distinct()))
    return [str(s) for s in ("XS", "S", "M", "L", "XL", "XXL") if s in found]
