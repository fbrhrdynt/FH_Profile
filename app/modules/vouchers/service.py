import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ShopError
from app.core.money import percent_of, rupiah
from app.core.security import sign
from app.db import now
from app.modules.orders.models import Order
from app.modules.vouchers.models import Voucher, VoucherRedemption


def customer_key(email: str) -> str:
    return sign(email.strip().lower(), "customer")


def eligible(v: Voucher, lines: list[tuple[uuid.UUID, int]]) -> int:
    """The part of the cart the voucher may touch."""
    return sum(amount for category, amount in lines if v.category_id in (None, category))


def discount(v: Voucher, goods: int, shipping: int) -> int:
    """What the voucher takes off the eligible goods, or off shipping for a shipping voucher."""
    base = shipping if v.kind == "shipping" else goods
    amount = percent_of(base, v.value) if v.kind == "percent" else v.value
    if v.max_discount is not None:
        amount = min(amount, v.max_discount)
    return min(amount, base)


async def find(
    db: AsyncSession, code: str, lines: list[tuple[uuid.UUID, int]], email: str = "", lock: bool = False
) -> Voucher:
    q = select(Voucher).where(Voucher.code == code.strip().upper())
    v = await db.scalar(q.with_for_update() if lock else q)
    t = now()
    if v is None or not v.is_active or (v.starts_at and v.starts_at > t):
        raise ShopError("Kode voucher tidak ditemukan.", "voucher")
    if v.ends_at and v.ends_at <= t:
        raise ShopError("Voucher ini sudah berakhir.", "voucher")
    if v.quota_total is not None and v.used_count >= v.quota_total:
        raise ShopError("Kuota voucher ini sudah habis.", "voucher")
    if not eligible(v, lines):
        raise ShopError("Voucher ini tidak berlaku untuk isi keranjangmu.", "voucher")
    if sum(amount for _, amount in lines) < v.min_spend:
        raise ShopError("Voucher ini butuh belanja minimal %(amount)s.", "voucher", amount=rupiah(v.min_spend))
    if email and v.quota_per_customer:
        used = await db.scalar(
            select(func.count())
            .select_from(VoucherRedemption)
            .where(
                VoucherRedemption.voucher_id == v.id,
                VoucherRedemption.customer_key == customer_key(email),
                VoucherRedemption.status != "released",
            )
        )
        if (used or 0) >= v.quota_per_customer:
            raise ShopError("Kamu sudah memakai voucher ini.", "voucher")
    if email and v.first_order_only:
        bought = Order.status.not_in(("pending_payment", "expired", "cancelled"))
        same = Order.contact["email"].astext == email.strip().lower()
        if await db.scalar(select(func.count()).select_from(Order).where(same, bought)):
            raise ShopError("Voucher ini hanya untuk pesanan pertama.", "voucher")
    return v
