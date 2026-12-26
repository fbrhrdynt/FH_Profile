import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Row


class Voucher(Row):
    __tablename__ = "vouchers"
    __table_args__ = (
        CheckConstraint("kind in ('percent','amount','shipping')", name="kind"),
        CheckConstraint("value > 0 and (kind <> 'percent' or value <= 100)", name="value"),
        CheckConstraint("used_count >= 0 and (quota_total is null or used_count <= quota_total)", name="quota"),
        CheckConstraint("code = upper(code)", name="code"),
    )

    code: Mapped[str] = mapped_column(unique=True)
    kind: Mapped[str]
    value: Mapped[int] = mapped_column(BigInteger)
    max_discount: Mapped[int | None] = mapped_column(BigInteger)
    min_spend: Mapped[int] = mapped_column(BigInteger, default=0)
    quota_total: Mapped[int | None]
    quota_per_customer: Mapped[int | None]
    used_count: Mapped[int] = mapped_column(default=0)
    starts_at: Mapped[datetime | None]
    ends_at: Mapped[datetime | None]
    is_active: Mapped[bool] = mapped_column(default=True)
    first_order_only: Mapped[bool] = mapped_column(default=False)
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("categories.id"))


class VoucherRedemption(Row):
    __tablename__ = "voucher_redemptions"
    __table_args__ = (
        CheckConstraint("status in ('reserved','used','released')", name="status"),
        Index("ix_voucher_redemptions_customer", "voucher_id", "customer_key"),
    )

    voucher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vouchers.id"))
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id"), index=True)
    customer_key: Mapped[str]
    status: Mapped[str] = mapped_column(default="reserved")
