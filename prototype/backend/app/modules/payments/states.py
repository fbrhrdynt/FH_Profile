"""Payment state machine. Payment and order states stay separate."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, StrEnum
from typing import Final


class PaymentStatus(StrEnum):
    CREATED = "created"
    PENDING = "pending"
    AUTHORIZED = "authorized"
    PAID = "paid"
    FAILED = "failed"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    PARTIALLY_REFUNDED = "partially_refunded"
    REFUNDED = "refunded"
    DISPUTED = "disputed"


S = PaymentStatus
_DEAD: Final = frozenset({S.FAILED, S.EXPIRED, S.CANCELLED})

TRANSITIONS: Final[dict[PaymentStatus, frozenset[PaymentStatus]]] = {
    S.CREATED: frozenset({S.PENDING, S.AUTHORIZED, S.PAID}) | _DEAD,
    S.PENDING: frozenset({S.AUTHORIZED, S.PAID}) | _DEAD,
    S.AUTHORIZED: frozenset({S.PAID}) | _DEAD,
    S.PAID: frozenset({S.PARTIALLY_REFUNDED, S.REFUNDED, S.DISPUTED}),
    S.PARTIALLY_REFUNDED: frozenset({S.PARTIALLY_REFUNDED, S.REFUNDED, S.DISPUTED}),
    S.DISPUTED: frozenset({S.PAID, S.REFUNDED}),
    S.REFUNDED: frozenset(),
    # Money can arrive after a payment was written off. It is never discarded.
    S.FAILED: frozenset({S.PAID}),
    S.EXPIRED: frozenset({S.PAID}),
    S.CANCELLED: frozenset({S.PAID}),
}


class Move(Enum):
    APPLY = "apply"
    UNCHANGED = "unchanged"  # same state again
    STALE = "stale"  # an older message; ignored, never moves backwards


@dataclass(frozen=True)
class Step:
    move: Move
    status: PaymentStatus
    late_payment: bool = False


def advance(current: PaymentStatus, incoming: PaymentStatus) -> Step:
    if incoming in TRANSITIONS[current]:
        late = current in _DEAD and incoming is S.PAID
        return Step(Move.APPLY, incoming, late_payment=late)
    if incoming is current:
        return Step(Move.UNCHANGED, current)
    return Step(Move.STALE, current)
