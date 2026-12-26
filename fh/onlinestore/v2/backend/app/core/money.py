"""Money as integer minor units plus an ISO 4217 code. No floats anywhere.

Store convention: IDR is handled in whole rupiah (exponent 0). ISO 4217 lists
two decimals for IDR, but Indonesian payment gateways bill whole rupiah.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

CURRENCY_EXPONENT: Final[dict[str, int]] = {"IDR": 0, "USD": 2, "SGD": 2}

# Above any realistic order, and safely inside PostgreSQL bigint and JS numbers.
MAX_AMOUNT: Final = 10**15

_DECIMAL = re.compile(r"(\d{1,16})(?:\.(\d{1,6}))?")


class CurrencyMismatch(ValueError):
    """Two amounts in different currencies were combined."""


def _require_int(value: object, name: str) -> int:
    if type(value) is not int:  # bool and float are rejected on purpose
        raise TypeError(f"{name} must be an int, got {type(value).__name__}")
    return value


@dataclass(frozen=True, slots=True)
class Money:
    amount_minor: int
    currency: str

    def __post_init__(self) -> None:
        _require_int(self.amount_minor, "amount_minor")
        if self.currency not in CURRENCY_EXPONENT:
            raise ValueError(f"unsupported currency: {self.currency!r}")
        if abs(self.amount_minor) > MAX_AMOUNT:
            raise ValueError("amount out of range")

    def _same(self, other: Money) -> None:
        if self.currency != other.currency:
            raise CurrencyMismatch(f"{self.currency} != {other.currency}")

    def __add__(self, other: Money) -> Money:
        self._same(other)
        return Money(self.amount_minor + other.amount_minor, self.currency)

    def __sub__(self, other: Money) -> Money:
        self._same(other)
        return Money(self.amount_minor - other.amount_minor, self.currency)

    def times(self, quantity: int) -> Money:
        _require_int(quantity, "quantity")
        return Money(self.amount_minor * quantity, self.currency)

    def to_api(self) -> dict[str, int | str]:
        return {"amount_minor": self.amount_minor, "currency": self.currency}

    @classmethod
    def from_decimal_string(cls, text: str, currency: str) -> Money:
        """Parse a gateway amount such as ``"10000.00"`` without using floats."""
        match = _DECIMAL.fullmatch(text)
        if match is None:
            raise ValueError(f"not a plain decimal amount: {text!r}")
        exponent = CURRENCY_EXPONENT[currency]
        whole, fraction = match.group(1), match.group(2) or ""
        if fraction[exponent:].strip("0"):
            raise ValueError(f"{currency} cannot hold the fraction in {text!r}")
        scaled = fraction[:exponent].ljust(exponent, "0")
        return cls(int(whole + scaled), currency)


def percent_floor(amount: int, basis_points: int) -> int:
    """``basis_points`` of ``amount``, rounded down. 1000 basis points = 10%."""
    _require_int(amount, "amount")
    _require_int(basis_points, "basis_points")
    if amount < 0 or not 0 <= basis_points <= 10_000:
        raise ValueError("amount must be >= 0 and basis_points within 0..10000")
    return amount * basis_points // 10_000


def divide_half_up(numerator: int, denominator: int) -> int:
    """Integer division rounding half up, for non-negative values."""
    if numerator < 0 or denominator <= 0:
        raise ValueError("expected numerator >= 0 and denominator > 0")
    return (numerator * 2 + denominator) // (denominator * 2)


def allocate(total: int, weights: Sequence[int]) -> list[int]:
    """Split ``total`` across ``weights`` by largest remainder.

    The parts always sum to ``total``, and no part exceeds its weight when
    ``total <= sum(weights)``. Ties go to the earlier line, so the split is
    deterministic and partial refunds can be reproduced exactly.
    """
    _require_int(total, "total")
    if total < 0 or any(w < 0 for w in weights):
        raise ValueError("total and weights must be non-negative")
    weight_sum = sum(weights)
    if weight_sum == 0:
        if total:
            raise ValueError("cannot allocate a non-zero total over zero weights")
        return [0] * len(weights)
    parts = [total * w // weight_sum for w in weights]
    remainders = sorted(
        range(len(weights)), key=lambda i: (-(total * weights[i] % weight_sum), i)
    )
    for i in remainders[: total - sum(parts)]:
        parts[i] += 1
    return parts
