"""Coupon eligibility. Pure rules; usage locking happens in the database.

Decisions recorded here (see IMPLEMENTATION_PLAN.md):
- Minimum spend is measured on the *eligible* items, so an excluded product
  cannot be used to unlock a discount.
- Exclusions win over inclusions. No inclusions means every product.
- One coupon per order. Percentage discounts round down.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from app.core.money import percent_floor

_CODE = re.compile(r"[A-Z0-9_-]{3,32}")


class CouponKind(StrEnum):
    PERCENT = "percent"  # value is in basis points
    FIXED = "fixed"  # value is in minor units
    FREE_SHIPPING = "free_shipping"


class Reason(StrEnum):
    INACTIVE = "inactive"
    NOT_STARTED = "not_started"
    EXPIRED = "expired"
    CURRENCY = "currency_mismatch"
    USAGE_LIMIT = "usage_limit_reached"
    CUSTOMER_LIMIT = "customer_limit_reached"
    FIRST_ORDER_ONLY = "first_order_only"
    NO_ELIGIBLE_ITEMS = "no_eligible_items"
    MIN_SPEND = "min_spend_not_met"


@dataclass(frozen=True)
class Scope:
    products: frozenset[int] = frozenset()
    categories: frozenset[int] = frozenset()
    collections: frozenset[int] = frozenset()

    def is_empty(self) -> bool:
        return not (self.products or self.categories or self.collections)

    def covers(self, item: ItemRef) -> bool:
        return (
            item.product_id in self.products
            or bool(item.category_ids & self.categories)
            or bool(item.collection_ids & self.collections)
        )


@dataclass(frozen=True)
class ItemRef:
    product_id: int
    subtotal_minor: int
    category_ids: frozenset[int] = frozenset()
    collection_ids: frozenset[int] = frozenset()


@dataclass(frozen=True)
class Coupon:
    code: str
    kind: CouponKind
    value: int
    currency: str
    active: bool = True
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    min_spend_minor: int = 0
    max_discount_minor: int | None = None
    usage_limit_total: int | None = None
    usage_limit_per_customer: int | None = None
    times_used: int = 0  # consumed plus currently held
    first_order_only: bool = False
    include: Scope = field(default_factory=Scope)
    exclude: Scope = field(default_factory=Scope)

    def __post_init__(self) -> None:
        if self.kind is CouponKind.PERCENT and not 1 <= self.value <= 10_000:
            raise ValueError("percent value is in basis points, 1..10000")
        if self.kind is CouponKind.FIXED and self.value <= 0:
            raise ValueError("fixed value must be positive")
        for moment in (self.starts_at, self.ends_at):
            if moment is not None and moment.tzinfo is None:
                raise ValueError("coupon schedule must be timezone-aware")


@dataclass(frozen=True)
class CustomerContext:
    uses_of_this_coupon: int = 0
    prior_paid_orders: int = 0


@dataclass(frozen=True)
class CouponResult:
    reason: Reason | None
    discount_minor: int = 0
    eligible: tuple[bool, ...] = ()
    free_shipping: bool = False
    shipping_cap_minor: int | None = None
    shortfall_minor: int = 0

    @property
    def ok(self) -> bool:
        return self.reason is None


def normalize_code(raw: str) -> str | None:
    """Canonical form used for storage and lookup, or ``None`` if malformed."""
    code = "".join(unicodedata.normalize("NFKC", raw).split()).upper()
    return code if _CODE.fullmatch(code) else None


def evaluate(
    coupon: Coupon,
    items: Sequence[ItemRef],
    customer: CustomerContext,
    currency: str,
    now: datetime,
) -> CouponResult:
    def reject(reason: Reason, shortfall: int = 0) -> CouponResult:
        return CouponResult(reason, shortfall_minor=shortfall)

    if not coupon.active:
        return reject(Reason.INACTIVE)
    if coupon.starts_at is not None and now < coupon.starts_at:
        return reject(Reason.NOT_STARTED)
    if coupon.ends_at is not None and now >= coupon.ends_at:
        return reject(Reason.EXPIRED)
    if coupon.currency != currency:
        return reject(Reason.CURRENCY)
    if coupon.usage_limit_total is not None and coupon.times_used >= coupon.usage_limit_total:
        return reject(Reason.USAGE_LIMIT)
    if (
        coupon.usage_limit_per_customer is not None
        and customer.uses_of_this_coupon >= coupon.usage_limit_per_customer
    ):
        return reject(Reason.CUSTOMER_LIMIT)
    if coupon.first_order_only and customer.prior_paid_orders > 0:
        return reject(Reason.FIRST_ORDER_ONLY)

    eligible = tuple(
        (coupon.include.is_empty() or coupon.include.covers(item))
        and not coupon.exclude.covers(item)
        for item in items
    )
    base = sum(i.subtotal_minor for i, ok in zip(items, eligible, strict=True) if ok)
    if base == 0:
        return reject(Reason.NO_ELIGIBLE_ITEMS)
    if base < coupon.min_spend_minor:
        return reject(Reason.MIN_SPEND, coupon.min_spend_minor - base)

    if coupon.kind is CouponKind.FREE_SHIPPING:
        return CouponResult(
            None,
            eligible=eligible,
            free_shipping=True,
            shipping_cap_minor=coupon.max_discount_minor,
        )
    if coupon.kind is CouponKind.PERCENT:
        discount = percent_floor(base, coupon.value)
    else:
        discount = coupon.value
    if coupon.max_discount_minor is not None:
        discount = min(discount, coupon.max_discount_minor)
    return CouponResult(None, discount_minor=min(discount, base), eligible=eligible)
