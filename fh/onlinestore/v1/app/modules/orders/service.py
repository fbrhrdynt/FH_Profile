"""Order state. Every change locks the order row first, then its variants in id order."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ShopError
from app.core.security import token_hash
from app.db import now
from app.modules.catalog.models import StockMovement, Variant
from app.modules.orders.models import Order
from app.modules.vouchers.models import Voucher, VoucherRedemption


async def by_token(db: AsyncSession, token: str) -> Order | None:
    return await db.scalar(select(Order).where(Order.public_token_hash == token_hash(token)))


async def locked(db: AsyncSession, order_id: uuid.UUID) -> Order:
    q = select(Order).where(Order.id == order_id).with_for_update().execution_options(populate_existing=True)
    return (await db.scalars(q)).one()


async def lock_variants(db: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, Variant]:
    q = select(Variant).where(Variant.id.in_(ids)).order_by(Variant.id).with_for_update()
    return {v.id: v for v in await db.scalars(q.execution_options(populate_existing=True))}


def _wanted(order: Order) -> dict[uuid.UUID, int]:
    return {i.variant_id: i.qty for i in order.items if i.variant_id}


async def _redemptions(db: AsyncSession, order: Order) -> list[tuple[VoucherRedemption, Voucher]]:
    q = (
        select(VoucherRedemption, Voucher)
        .join(Voucher, Voucher.id == VoucherRedemption.voucher_id)
        .where(VoucherRedemption.order_id == order.id)
        .order_by(Voucher.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return [(r, v) for r, v in await db.execute(q)]


async def release(db: AsyncSession, order: Order, status: str) -> None:
    """Expire or cancel an unpaid order: stock and voucher quota go back."""
    if order.status != "pending_payment":
        raise ShopError("Pesanan ini tidak bisa dibatalkan lagi.")
    variants = await lock_variants(db, list(_wanted(order)))
    for vid, qty in _wanted(order).items():
        if vid in variants:
            variants[vid].stock_reserved -= qty
    for r, v in await _redemptions(db, order):
        r.status = "released"
        v.used_count -= 1
    order.status = status
    if order.payment.status in ("pending", "review", "failed"):
        order.payment.status = "expired" if status == "expired" else "failed"


async def mark_paid(db: AsyncSession, order: Order, actor_id: uuid.UUID | None) -> None:
    """Money confirmed. An expired order comes back only when its stock is still there."""
    if order.status not in ("pending_payment", "expired"):
        raise ShopError("Pesanan ini sudah diproses.")
    late = order.status == "expired"
    variants = await lock_variants(db, list(_wanted(order)))
    if late and any(vid not in variants or variants[vid].available < q for vid, q in _wanted(order).items()):
        raise ShopError("Stok pesanan ini sudah terjual ke orang lain. Kembalikan uang pembeli secara manual.")
    for vid, qty in _wanted(order).items():
        v = variants[vid]
        v.stock_on_hand -= qty
        if not late:
            v.stock_reserved -= qty
        db.add(StockMovement(variant_id=vid, delta=-qty, reason="sale", order_id=order.id, actor_id=actor_id))
    for r, voucher in await _redemptions(db, order):
        if r.status == "released":
            voucher.used_count = min(voucher.used_count + 1, voucher.quota_total or voucher.used_count + 1)
        r.status = "used"
    order.payment.status = "paid"
    order.status = "paid"


async def expire_due(db: AsyncSession) -> int:
    """Orders under review wait for the admin, however long that takes."""
    q = select(Order.id).where(Order.status == "pending_payment", Order.expires_at < now()).limit(100)
    done = 0
    for order_id in list(await db.scalars(q)):
        order = await locked(db, order_id)
        if order.status == "pending_payment" and order.expires_at < now() and order.payment.status != "review":
            await release(db, order, "expired")
            done += 1
        await db.commit()
    return done
