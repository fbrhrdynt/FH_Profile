import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Row

PAYMENT_STATUS = ("pending", "review", "paid", "failed", "expired", "refunded", "partially_refunded")


class Payment(Row):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(f"status in {PAYMENT_STATUS}", name="status"),
        CheckConstraint("amount > 0", name="amount"),
        UniqueConstraint("provider", "provider_order_ref"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id"), index=True)
    provider: Mapped[str]
    method: Mapped[str]
    provider_order_ref: Mapped[str]
    amount: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(default="pending")
    expires_at: Mapped[datetime]
    proofs: Mapped[list["ManualProof"]] = relationship(lazy="selectin", order_by="ManualProof.created_at")
    refunds: Mapped[list["Refund"]] = relationship(lazy="selectin", order_by="Refund.created_at")

    @property
    def refunded(self) -> int:
        return sum(r.amount for r in self.refunds)


class ManualProof(Row):
    __tablename__ = "manual_proofs"
    __table_args__ = (CheckConstraint("status in ('waiting','approved','rejected')", name="status"),)

    payment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payments.id"), index=True)
    file_path: Mapped[str]
    status: Mapped[str] = mapped_column(default="waiting")
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    note: Mapped[str] = mapped_column(default="")


class Refund(Row):
    """Money sent back by hand. This records it; the transfer itself happens at the bank."""

    __tablename__ = "refunds"
    __table_args__ = (CheckConstraint("amount > 0", name="amount"),)

    payment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payments.id"), index=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str]
    restocked: Mapped[bool] = mapped_column(default=False)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("admin_users.id"))


class BankAccount(Row):
    __tablename__ = "bank_accounts"

    bank_name: Mapped[str]
    account_number: Mapped[str]
    holder_name: Mapped[str]
    is_active: Mapped[bool] = mapped_column(default=True)
