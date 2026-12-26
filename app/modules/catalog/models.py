import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Row, now


class Category(Row):
    __tablename__ = "categories"

    slug: Mapped[str] = mapped_column(unique=True)
    position: Mapped[int] = mapped_column(default=0)
    names: Mapped[list["CategoryTranslation"]] = relationship(lazy="selectin", cascade="all, delete-orphan")

    def name(self, locale: str) -> str:
        by = {t.locale: t.name for t in self.names}
        return by.get(locale) or by["id"]


class CategoryTranslation(Row):
    __tablename__ = "category_translations"
    __table_args__ = (UniqueConstraint("category_id", "locale"),)

    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"))
    locale: Mapped[str]
    name: Mapped[str]


class Product(Row):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("status in ('draft','active','archived')", name="status"),
        Index("ix_products_status_category", "status", "category_id"),
    )

    slug: Mapped[str] = mapped_column(unique=True)
    status: Mapped[str] = mapped_column(default="draft")
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("categories.id"))
    featured: Mapped[bool] = mapped_column(default=False)
    position: Mapped[int] = mapped_column(default=0)
    category: Mapped[Category] = relationship(lazy="selectin")
    texts: Mapped[list["ProductTranslation"]] = relationship(lazy="selectin", cascade="all, delete-orphan")
    variants: Mapped[list["Variant"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="Variant.position"
    )
    media: Mapped[list["Media"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="(Media.position, Media.created_at)"
    )

    def text(self, field: str, locale: str) -> str:
        by = {t.locale: getattr(t, field) for t in self.texts}
        return by.get(locale) or by.get("id") or ""


class ProductTranslation(Row):
    __tablename__ = "product_translations"
    __table_args__ = (UniqueConstraint("product_id", "locale"),)

    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    locale: Mapped[str]
    name: Mapped[str]
    description: Mapped[str] = mapped_column(default="")
    material: Mapped[str] = mapped_column(default="")
    care: Mapped[str] = mapped_column(default="")


class Variant(Row):
    __tablename__ = "variants"
    __table_args__ = (
        CheckConstraint("stock_on_hand >= 0 and stock_reserved >= 0 and stock_reserved <= stock_on_hand", name="stock"),
        CheckConstraint("price >= 0", name="price"),
        CheckConstraint("weight_gram > 0", name="weight"),
        CheckConstraint("sale_price is null or (sale_price > 0 and sale_price < price)", name="sale"),
        UniqueConstraint("product_id", "color_key", "size"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(default=0)
    sku: Mapped[str] = mapped_column(unique=True)
    size: Mapped[str]
    color_key: Mapped[str]
    color_name: Mapped[dict]  # {"id": ..., "en": ...}
    color_hex: Mapped[str]
    price: Mapped[int] = mapped_column(BigInteger)
    compare_at_price: Mapped[int | None] = mapped_column(BigInteger)
    sale_price: Mapped[int | None] = mapped_column(BigInteger)
    sale_starts_at: Mapped[datetime | None]
    sale_ends_at: Mapped[datetime | None]
    weight_gram: Mapped[int]
    stock_on_hand: Mapped[int] = mapped_column(default=0)
    stock_reserved: Mapped[int] = mapped_column(default=0)
    measurements: Mapped[dict] = mapped_column(default=dict)  # {"width": cm, "length": cm, "label": "chest"}
    product: Mapped[Product] = relationship(back_populates="variants", lazy="raise")

    @property
    def on_sale(self) -> bool:
        t = now()
        started = self.sale_starts_at is None or self.sale_starts_at <= t
        return self.sale_price is not None and started and (self.sale_ends_at is None or self.sale_ends_at > t)

    @property
    def selling_price(self) -> int:
        """What a buyer pays right now. Every total uses this, never `price` alone."""
        return self.sale_price if self.on_sale and self.sale_price is not None else self.price

    @property
    def crossed_price(self) -> int | None:
        return self.price if self.on_sale else self.compare_at_price

    @property
    def available(self) -> int:
        return self.stock_on_hand - self.stock_reserved

    def color(self, locale: str) -> str:
        return self.color_name.get(locale) or self.color_name["id"]


class Media(Row):
    __tablename__ = "media"
    __table_args__ = (CheckConstraint("kind in ('image','spin_frame','model_glb')", name="kind"),)

    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    color_key: Mapped[str | None]
    kind: Mapped[str]
    position: Mapped[int] = mapped_column(default=0)
    path: Mapped[str]
    width: Mapped[int] = mapped_column(default=0)
    height: Mapped[int] = mapped_column(default=0)
    alt: Mapped[dict] = mapped_column(default=dict)
    cutout_cm: Mapped[int | None]  # real height of the trimmed "-cut" photo, for the scale line-up
    look: Mapped[dict | None]  # fabric and colour for the built-in 3D garments


class StockMovement(Row):
    __tablename__ = "stock_movements"

    variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("variants.id", ondelete="CASCADE"), index=True)
    delta: Mapped[int]
    reason: Mapped[str]
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orders.id"))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))


class ProductLink(Row):
    """ "Wear it with": hand-picked companions of a product."""

    __tablename__ = "product_links"
    __table_args__ = (
        UniqueConstraint("product_id", "related_id"),
        CheckConstraint("product_id <> related_id", name="self"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    related_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(default=0)
