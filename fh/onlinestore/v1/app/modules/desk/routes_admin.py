"""The admin's front desk: what needs doing, how sales are going, and quick search."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import Date, String, and_, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.i18n import ZONE
from app.db import DB, now
from app.modules.auth.passkeys import of_user
from app.modules.catalog.models import Product, ProductTranslation, Variant
from app.modules.orders.models import Order
from app.modules.payments.models import Payment
from app.web import Admin, render

router = APIRouter(prefix="/admin")
SOLD = ("paid", "processing", "shipped", "completed")
RANGES = (7, 30, 90)
IN_REVIEW = Order.id.in_(select(Payment.order_id).where(Payment.status == "review"))
# The road an order travels. Each stop is a filter on the orders page.
STOPS = {
    "review": and_(Order.status == "pending_payment", IN_REVIEW),
    "pending_payment": and_(Order.status == "pending_payment", ~IN_REVIEW),
    "paid": Order.status == "paid",
    "processing": Order.status == "processing",
    "shipped": Order.status == "shipped",
}


@dataclass(frozen=True)
class Stop:
    key: str
    count: int
    oldest: datetime | None


@dataclass(frozen=True)
class Sales:
    days: int
    total: int
    orders: int
    before: int
    bars: list[tuple[date, int, int]]

    @property
    def top(self) -> int:
        return max((b[1] for b in self.bars), default=0)

    @property
    def ceiling(self) -> int:
        """The axis ends on a round number at or above the best day."""
        step = 10 ** max(4, len(str(self.top)) - 1)
        return next(step * k // 2 for k in range(1, 40) if step * k // 2 >= self.top) if self.top else 0

    @property
    def change(self) -> int | None:
        return round((self.total - self.before) * 100 / self.before) if self.before else None


async def stops(db: AsyncSession) -> list[Stop]:
    out = []
    for key, rule in STOPS.items():
        count, oldest = (await db.execute(select(func.count(), func.min(Order.created_at)).where(rule))).one()
        out.append(Stop(key, count, oldest))
    return out


async def sales_of(db: AsyncSession, days: int) -> Sales:
    today = now().astimezone(ZONE).date()
    first = today - timedelta(days=days - 1)
    day = cast(func.timezone(str(ZONE), Order.created_at), Date)
    rows = await db.execute(
        select(day, func.sum(Order.grand_total), func.count())
        .where(Order.status.in_(SOLD), day > first - timedelta(days=days + 1))
        .group_by(day)
    )
    by = {d: (int(total), n) for d, total, n in rows}
    bars = [(d := first + timedelta(days=i), *by.get(d, (0, 0))) for i in range(days)]
    before = sum(v[0] for d, v in by.items() if first - timedelta(days=days) <= d < first)
    return Sales(days, sum(b[1] for b in bars), sum(b[2] for b in bars), before, bars)


@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, db: DB, user: Admin) -> Response:
    waiting = or_(STOPS["review"], STOPS["paid"], STOPS["processing"])
    queue = list(await db.scalars(select(Order).where(waiting).order_by(Order.created_at).limit(8)))
    left = Variant.stock_on_hand - Variant.stock_reserved
    low = list(
        await db.execute(
            select(Variant, Product)
            .join(Product, Product.id == Variant.product_id)
            .where(Product.status == "active", left <= 3)
            .order_by(left, Product.position, Variant.position)
            .limit(8)
        )
    )
    source = Order.utm["last"]["utm_campaign"].astext
    amount = func.sum(Order.grand_total)
    campaigns = await db.execute(
        select(source, func.count(), amount)
        .where(Order.status.in_(SOLD), source.is_not(None), Order.created_at > now() - timedelta(days=30))
        .group_by(source)
        .order_by(amount.desc())
        .limit(6)
    )
    return await render(
        request, db, "admin/dashboard.html", user=user, stops=await stops(db), queue=queue, low=low,
        sales=await sales_of(db, 30), ranges=RANGES, campaigns=[(n, k, int(t)) for n, k, t in campaigns],
        offer_passkey=not await of_user(db, user.id),
    )  # fmt: skip


@router.get("/sales", response_class=HTMLResponse)
async def sales(request: Request, db: DB, user: Admin, days: int = 30) -> Response:
    days = days if days in RANGES else 30
    return await render(request, db, "admin/_sales.html", user=user, sales=await sales_of(db, days), ranges=RANGES)


@router.get("/find", response_class=HTMLResponse)
async def find(request: Request, db: DB, user: Admin, q: str = "") -> Response:
    q = q.strip()[:60]
    orders: list[Order] = []
    products: list[Product] = []
    if len(q) >= 2:
        like = f"%{q}%"
        contact = or_(*(Order.contact[k].astext.ilike(like) for k in ("name", "email", "phone")))
        found = select(Order).where(or_(Order.number.ilike(like), contact))
        orders = list(await db.scalars(found.order_by(Order.created_at.desc()).limit(6)))
        named = select(ProductTranslation.product_id).where(ProductTranslation.name.ilike(like))
        sku = select(Variant.product_id).where(cast(Variant.sku, String).ilike(like))
        match = select(Product).where(or_(Product.id.in_(named), Product.id.in_(sku)))
        products = list(await db.scalars(match.order_by(Product.position).limit(6)))
    return await render(request, db, "admin/_find.html", user=user, q=q, orders=orders, products=products)
