"""The one pricing service: product display, cart, checkout and order snapshots.

Order of operations (07_COMMERCE_OPERATIONS.md):
base price -> scheduled price -> coupon -> shipping (and free shipping) -> tax.

Inputs come from the database. Totals sent by a client are never read.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from app.core.money import CURRENCY_EXPONENT, allocate, divide_half_up
from app.modules.promotions.coupons import (
    Coupon,
    CustomerContext,
    ItemRef,
    Reason,
    evaluate,
)

MAX_QUANTITY = 99


class PricingError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ScheduledPrice:
    amount_minor: int
    starts_at: datetime
    ends_at: datetime

    def active(self, now: datetime) -> bool:
        return self.starts_at <= now < self.ends_at


@dataclass(frozen=True)
class Line:
    variant_id: int
    product_id: int
    quantity: int
    base_minor: int
    compare_at_minor: int | None = None
    scheduled: ScheduledPrice | None = None
    category_ids: frozenset[int] = frozenset()
    collection_ids: frozenset[int] = frozenset()


@dataclass(frozen=True)
class TaxPolicy:
    rate_basis_points: int = 0
    inclusive: bool = True  # prices shown already contain the tax


@dataclass(frozen=True)
class ShippingCharge:
    price_minor: int
    free_from_subtotal_minor: int | None = None  # automatic free-shipping campaign


@dataclass(frozen=True)
class PricedLine:
    variant_id: int
    quantity: int
    unit_minor: int
    compare_at_minor: int | None
    subtotal_minor: int
    discount_minor: int
    total_minor: int


@dataclass(frozen=True)
class Quote:
    currency: str
    lines: tuple[PricedLine, ...]
    subtotal_minor: int
    discount_minor: int
    shipping_minor: int  # after any free shipping
    shipping_discount_minor: int
    tax_minor: int
    tax_inclusive: bool
    total_minor: int
    coupon_code: str | None
    coupon_rejection: Reason | None
    coupon_shortfall_minor: int


def unit_price(line: Line, now: datetime) -> tuple[int, int | None]:
    """Current unit price and the struck-through price, if it is honest to show one."""
    price = line.base_minor
    compare_at = line.compare_at_minor
    if line.scheduled is not None and line.scheduled.active(now):
        price = line.scheduled.amount_minor
        compare_at = max(compare_at or 0, line.base_minor)
    if compare_at is not None and compare_at <= price:
        compare_at = None
    return price, compare_at


def quote(
    lines: Sequence[Line],
    *,
    currency: str,
    now: datetime,
    tax: TaxPolicy,
    shipping: ShippingCharge | None = None,
    coupon: Coupon | None = None,
    customer: CustomerContext = CustomerContext(),
) -> Quote:
    if currency not in CURRENCY_EXPONENT:
        raise PricingError("unsupported_currency")
    if now.tzinfo is None:
        raise PricingError("naive_datetime")
    if not lines:
        raise PricingError("empty_cart")
    if not 0 <= tax.rate_basis_points <= 10_000:
        raise PricingError("bad_tax_rate")
    seen: set[int] = set()
    for line in lines:
        if type(line.quantity) is not int or not 1 <= line.quantity <= MAX_QUANTITY:
            raise PricingError("bad_quantity")
        if line.base_minor < 0 or (line.scheduled and line.scheduled.amount_minor < 0):
            raise PricingError("negative_price")
        if line.variant_id in seen:
            raise PricingError("duplicate_line")
        seen.add(line.variant_id)

    prices = [unit_price(line, now) for line in lines]
    subtotals = [price * line.quantity for (price, _), line in zip(prices, lines, strict=True)]
    subtotal = sum(subtotals)

    discounts = [0] * len(lines)
    applied_code: str | None = None
    rejection: Reason | None = None
    shortfall = 0
    coupon_free_shipping = False
    shipping_cap: int | None = None
    if coupon is not None:
        refs = [
            ItemRef(line.product_id, amount, line.category_ids, line.collection_ids)
            for line, amount in zip(lines, subtotals, strict=True)
        ]
        result = evaluate(coupon, refs, customer, currency, now)
        if result.ok:
            applied_code = coupon.code
            coupon_free_shipping = result.free_shipping
            shipping_cap = result.shipping_cap_minor
            weights = [s if ok else 0 for s, ok in zip(subtotals, result.eligible, strict=True)]
            discounts = allocate(result.discount_minor, weights)
        else:
            rejection = result.reason
            shortfall = result.shortfall_minor
    discount = sum(discounts)
    merchandise = subtotal - discount

    shipping_price = shipping.price_minor if shipping else 0
    if shipping_price < 0:
        raise PricingError("negative_price")
    shipping_discount = 0
    if shipping is not None:
        threshold = shipping.free_from_subtotal_minor
        if threshold is not None and merchandise >= threshold:
            shipping_discount = shipping_price
        elif coupon_free_shipping:
            cap = shipping_price if shipping_cap is None else shipping_cap
            shipping_discount = min(shipping_price, cap)
    shipping_due = shipping_price - shipping_discount

    rate = tax.rate_basis_points
    if tax.inclusive:
        tax_amount = divide_half_up(merchandise * rate, 10_000 + rate)
        total = merchandise + shipping_due
    else:
        tax_amount = divide_half_up(merchandise * rate, 10_000)
        total = merchandise + shipping_due + tax_amount

    priced = tuple(
        PricedLine(
            variant_id=line.variant_id,
            quantity=line.quantity,
            unit_minor=price,
            compare_at_minor=compare_at,
            subtotal_minor=amount,
            discount_minor=cut,
            total_minor=amount - cut,
        )
        for line, (price, compare_at), amount, cut in zip(
            lines, prices, subtotals, discounts, strict=True
        )
    )
    return Quote(
        currency=currency,
        lines=priced,
        subtotal_minor=subtotal,
        discount_minor=discount,
        shipping_minor=shipping_due,
        shipping_discount_minor=shipping_discount,
        tax_minor=tax_amount,
        tax_inclusive=tax.inclusive,
        total_minor=total,
        coupon_code=applied_code,
        coupon_rejection=rejection,
        coupon_shortfall_minor=shortfall,
    )
