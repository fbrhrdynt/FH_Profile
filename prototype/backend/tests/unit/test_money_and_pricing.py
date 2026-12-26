import random
from datetime import UTC, datetime, timedelta

import pytest
from app.modules.pricing.engine import (
    Line,
    PricingError,
    ScheduledPrice,
    ShippingCharge,
    TaxPolicy,
    quote,
)
from app.modules.promotions.coupons import (
    Coupon,
    CouponKind,
    CustomerContext,
    Reason,
    Scope,
    normalize_code,
)

from app.core.money import CurrencyMismatch, Money, allocate, divide_half_up, percent_floor

NOW = datetime(2026, 12, 26, 3, 0, tzinfo=UTC)
NO_TAX = TaxPolicy(0, inclusive=True)


def q(lines, **kw):
    kw.setdefault("tax", NO_TAX)
    return quote(lines, currency="IDR", now=NOW, **kw)


def coupon(**kw):
    base = dict(code="SAVE10", kind=CouponKind.PERCENT, value=1000, currency="IDR")
    return Coupon(**(base | kw))


def line(variant=1, price=100_000, qty=1, **kw):
    return Line(variant_id=variant, product_id=kw.pop("product", variant), quantity=qty, base_minor=price, **kw)


# --- money ------------------------------------------------------------------


def test_money_refuses_floats_bools_and_mixed_currencies():
    with pytest.raises(TypeError):
        Money(10.0, "IDR")
    with pytest.raises(TypeError):
        Money(True, "IDR")
    with pytest.raises(CurrencyMismatch):
        Money(1, "IDR") + Money(1, "USD")


@pytest.mark.parametrize(
    "text,currency,expected",
    [
        ("10000.00", "IDR", 10000),
        ("10000", "IDR", 10000),
        ("12.5", "USD", 1250),
    ],
)
def test_gateway_amount_strings(text, currency, expected):
    assert Money.from_decimal_string(text, currency).amount_minor == expected


@pytest.mark.parametrize("text", ["10000.50", "1e5", "-5", " 10", "10,000", "", "1.", "NaN"])
def test_bad_amount_strings_are_refused(text):
    with pytest.raises(ValueError):
        Money.from_decimal_string(text, "IDR")


def test_rounding_rules():
    assert percent_floor(99_999, 1000) == 9_999  # discounts round down
    assert divide_half_up(5, 2) == 3 and divide_half_up(4, 3) == 1


def test_allocation_is_exact_and_bounded():
    rng = random.Random(7)
    for _ in range(3000):
        weights = [rng.randrange(0, 500_000) for _ in range(rng.randrange(1, 8))]
        total = rng.randrange(0, sum(weights) + 1)
        parts = allocate(total, weights)
        assert sum(parts) == total
        assert all(0 <= p <= w for p, w in zip(parts, weights))
    assert allocate(100, [1, 1, 1]) == [34, 33, 33]


# --- pricing ----------------------------------------------------------------


def test_totals_are_computed_from_catalog_prices():
    result = q([line(1, 189_000, 2), line(2, 459_000)], shipping=ShippingCharge(18_000))
    assert (result.subtotal_minor, result.shipping_minor, result.total_minor) == (837_000, 18_000, 855_000)


def test_scheduled_price_applies_only_inside_its_window():
    sale = ScheduledPrice(80_000, NOW - timedelta(days=1), NOW + timedelta(days=1))
    on = q([line(price=100_000, scheduled=sale)]).lines[0]
    assert (on.unit_minor, on.compare_at_minor) == (80_000, 100_000)
    ended = ScheduledPrice(80_000, NOW - timedelta(days=2), NOW)  # end is exclusive
    off = q([line(price=100_000, scheduled=ended)]).lines[0]
    assert (off.unit_minor, off.compare_at_minor) == (100_000, None)


def test_struck_price_is_hidden_unless_it_is_really_higher():
    assert q([line(price=100_000, compare_at_minor=90_000)]).lines[0].compare_at_minor is None


def test_percent_coupon_with_cap_is_allocated_to_eligible_lines_only():
    result = q(
        [line(1, 300_000), line(2, 100_000, category_ids=frozenset({9})), line(3, 100_000)],
        coupon=coupon(value=2000, max_discount_minor=60_000, exclude=Scope(categories=frozenset({9}))),
    )
    assert result.discount_minor == 60_000  # 20% of 400k is 80k, capped
    assert [l.discount_minor for l in result.lines] == [45_000, 0, 15_000]


def test_exclusion_beats_inclusion():
    both = coupon(include=Scope(products=frozenset({1})), exclude=Scope(products=frozenset({1})))
    result = q([line(1)], coupon=both)
    assert result.coupon_rejection is Reason.NO_ELIGIBLE_ITEMS and result.discount_minor == 0


def test_minimum_spend_counts_eligible_items_only():
    scoped = coupon(min_spend_minor=200_000, include=Scope(products=frozenset({1})))
    result = q([line(1, 150_000), line(2, 900_000)], coupon=scoped)
    assert result.coupon_rejection is Reason.MIN_SPEND
    assert result.coupon_shortfall_minor == 50_000
    assert result.total_minor == 1_050_000


def test_fixed_coupon_never_exceeds_the_goods():
    result = q(
        [line(price=30_000)], coupon=coupon(kind=CouponKind.FIXED, value=50_000), shipping=ShippingCharge(18_000)
    )
    assert result.discount_minor == 30_000 and result.total_minor == 18_000


def test_automatic_free_shipping_uses_the_discounted_goods_total():
    ship = ShippingCharge(18_000, free_from_subtotal_minor=300_000)
    assert q([line(price=320_000)], shipping=ship).shipping_minor == 0
    discounted = q([line(price=320_000)], shipping=ship, coupon=coupon())  # 288k after 10%
    assert discounted.shipping_minor == 18_000


def test_free_shipping_coupon_respects_its_cap():
    free = coupon(kind=CouponKind.FREE_SHIPPING, value=0, max_discount_minor=10_000)
    result = q([line()], shipping=ShippingCharge(18_000), coupon=free)
    assert (result.shipping_minor, result.shipping_discount_minor) == (8_000, 10_000)
    assert result.discount_minor == 0


def test_inclusive_and_exclusive_tax():
    inclusive = q([line(price=111_000)], tax=TaxPolicy(1100, inclusive=True))
    assert (inclusive.tax_minor, inclusive.total_minor) == (11_000, 111_000)
    exclusive = q([line(price=100_000)], tax=TaxPolicy(1100, inclusive=False))
    assert (exclusive.tax_minor, exclusive.total_minor) == (11_000, 111_000)


@pytest.mark.parametrize(
    "lines,code",
    [
        ([], "empty_cart"),
        ([line(qty=0)], "bad_quantity"),
        ([line(qty=100)], "bad_quantity"),
        ([line(price=-1)], "negative_price"),
        ([line(1), line(1)], "duplicate_line"),
    ],
)
def test_invalid_carts_are_refused(lines, code):
    with pytest.raises(PricingError) as error:
        q(lines)
    assert error.value.code == code


def test_invariants_hold_for_random_carts():
    rng = random.Random(11)
    for _ in range(1500):
        lines = [line(i, rng.randrange(0, 900_000), rng.randrange(1, 6)) for i in range(1, rng.randrange(2, 7))]
        kind = rng.choice(list(CouponKind))
        value = rng.randrange(1, 10_001) if kind is CouponKind.PERCENT else rng.randrange(1, 10**6)
        inclusive = rng.random() < 0.5
        result = q(
            lines,
            coupon=coupon(kind=kind, value=value),
            shipping=ShippingCharge(rng.randrange(0, 50_000), rng.choice([None, 500_000])),
            tax=TaxPolicy(rng.choice([0, 1100, 1200]), inclusive),
        )
        assert 0 <= result.discount_minor <= result.subtotal_minor
        assert sum(l.total_minor for l in result.lines) == (result.subtotal_minor - result.discount_minor)
        extra = 0 if inclusive else result.tax_minor
        assert result.total_minor == (result.subtotal_minor - result.discount_minor + result.shipping_minor + extra)


# --- coupon rules -----------------------------------------------------------


@pytest.mark.parametrize(
    "changes,customer,reason",
    [
        (dict(active=False), {}, Reason.INACTIVE),
        (dict(starts_at=NOW + timedelta(seconds=1)), {}, Reason.NOT_STARTED),
        (dict(ends_at=NOW), {}, Reason.EXPIRED),
        (dict(currency="USD"), {}, Reason.CURRENCY),
        (dict(usage_limit_total=5, times_used=5), {}, Reason.USAGE_LIMIT),
        (dict(usage_limit_per_customer=1), dict(uses_of_this_coupon=1), Reason.CUSTOMER_LIMIT),
        (dict(first_order_only=True), dict(prior_paid_orders=1), Reason.FIRST_ORDER_ONLY),
    ],
)
def test_coupon_rejections(changes, customer, reason):
    result = q([line()], coupon=coupon(**changes), customer=CustomerContext(**customer))
    assert result.coupon_rejection is reason and result.total_minor == 100_000


def test_coupon_codes_are_normalised():
    assert normalize_code("  save10 ") == "SAVE10"
    assert normalize_code("ｓａｖｅ１０") == "SAVE10"  # full-width input
    assert normalize_code("x") is None and normalize_code("DROP TABLE;") is None
