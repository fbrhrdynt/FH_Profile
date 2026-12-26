import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, Sequence
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, Row
from app.modules.payments.models import Payment

ORDER_STATUS = ("pending_payment", "paid", "processing", "shipped", "completed", "cancelled", "expired", "refunded")
order_number = Sequence("order_number_seq", start=1001, metadata=Base.metadata)


class Order(Row):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(f"status in {ORDER_STATUS}", name="status"),
        CheckConstraint(
            "grand_total = subtotal - product_discount + shipping_cost - shipping_discount + fee_total", name="total"
        ),
        CheckConstraint("product_discount <= subtotal and shipping_discount <= shipping_cost", name="discount"),
        Index("ix_orders_status_created", "status", "created_at"),
    )

    number: Mapped[str] = mapped_column(unique=True)
    public_token_hash: Mapped[str] = mapped_column(unique=True)
    public_token_enc: Mapped[str]
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    status: Mapped[str] = mapped_column(default="pending_payment")
    locale: Mapped[str]
    contact: Mapped[dict]
    address: Mapped[dict]
    subtotal: Mapped[int] = mapped_column(BigInteger)
    product_discount: Mapped[int] = mapped_column(BigInteger)
    shipping_cost: Mapped[int] = mapped_column(BigInteger)
    shipping_discount: Mapped[int] = mapped_column(BigInteger)
    fee_total: Mapped[int] = mapped_column(BigInteger)
    grand_total: Mapped[int] = mapped_column(BigInteger)
    tax_included: Mapped[int] = mapped_column(BigInteger, default=0)  # part of the total, for information
    utm: Mapped[dict] = mapped_column(default=dict)
    expires_at: Mapped[datetime]
    items: Mapped[list["OrderItem"]] = relationship(lazy="selectin", order_by="OrderItem.created_at")
    payments: Mapped[list[Payment]] = relationship(lazy="selectin", order_by="Payment.created_at")
    shipment: Mapped["Shipment"] = relationship(lazy="selectin")

    @property
    def payment(self) -> Payment:
        return self.payments[-1]


class OrderItem(Row):
    __tablename__ = "order_items"

    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id"), index=True)
    variant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("variants.id", ondelete="SET NULL"))
    name: Mapped[str]
    sku: Mapped[str]
    color: Mapped[str]
    size: Mapped[str]
    image: Mapped[str]
    price: Mapped[int] = mapped_column(BigInteger)
    qty: Mapped[int]


class Shipment(Row):
    __tablename__ = "shipments"

    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id"), unique=True)
    courier: Mapped[str]
    courier_code: Mapped[str] = mapped_column(default="")
    service: Mapped[str]
    days: Mapped[str] = mapped_column(default="")
    cost: Mapped[int] = mapped_column(BigInteger)
    tracking_number: Mapped[str | None]
    shipped_at: Mapped[datetime | None]
