import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ShopError
from app.db import now
from app.modules.auth.models import AdminUser
from app.modules.orders import service as orders
from app.modules.orders.models import Order
from app.modules.payments.models import BankAccount, ManualProof, Payment

RETRY_WINDOW = timedelta(hours=24)


async def bank_accounts(db: AsyncSession) -> list[BankAccount]:
    return list(await db.scalars(select(BankAccount).where(BankAccount.is_active).order_by(BankAccount.created_at)))


async def attach_proof(db: AsyncSession, order_id: uuid.UUID, file_path: str) -> None:
    order = await orders.locked(db, order_id)
    p = order.payment
    if order.status != "pending_payment" or p.status not in ("pending", "review"):
        raise ShopError("Pesanan ini sudah tidak menunggu pembayaran.")
    if len(p.proofs) >= 5:
        raise ShopError("Bukti yang dikirim sudah cukup. Tunggu pemeriksaan dari toko.")
    db.add(ManualProof(payment_id=p.id, file_path=file_path))
    p.status = "review"
    await db.commit()


async def approve(db: AsyncSession, order_id: uuid.UUID, admin: AdminUser) -> Order:
    order = await orders.locked(db, order_id)
    await orders.mark_paid(db, order, admin.id)
    for proof in order.payment.proofs:
        if proof.status == "waiting":
            proof.status, proof.reviewed_by = "approved", admin.id
    return order


async def reject(db: AsyncSession, order_id: uuid.UUID, admin: AdminUser, note: str) -> Order:
    """The attempt fails and a new one opens, so the buyer can send another proof."""
    order = await orders.locked(db, order_id)
    p = order.payment
    if p.status != "review":
        raise ShopError("Tidak ada bukti transfer yang menunggu diperiksa.")
    if not note.strip():
        raise ShopError("Tulis alasan penolakan supaya pembeli tahu apa yang harus diperbaiki.")
    for proof in p.proofs:
        if proof.status == "waiting":
            proof.status, proof.reviewed_by, proof.note = "rejected", admin.id, note.strip()[:300]
    p.status = "failed"
    order.expires_at = max(order.expires_at, now() + RETRY_WINDOW)
    db.add(
        Payment(
            order_id=order.id,
            provider=p.provider,
            method=p.method,
            provider_order_ref=f"{order.number}-{len(order.payments) + 1}",
            amount=order.grand_total,
            expires_at=order.expires_at,
        )
    )
    return order
