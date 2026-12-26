"""Order state machine. The blueprint names payment states only; these are ours."""

from __future__ import annotations

from enum import StrEnum
from typing import Final


class OrderStatus(StrEnum):
    PENDING_PAYMENT = "pending_payment"
    PAID = "paid"
    NEEDS_REVIEW = "needs_review"  # money arrived but stock or checks disagree
    PROCESSING = "processing"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    REFUNDED = "refunded"


S = OrderStatus

TRANSITIONS: Final[dict[OrderStatus, frozenset[OrderStatus]]] = {
    S.PENDING_PAYMENT: frozenset({S.PAID, S.EXPIRED, S.CANCELLED, S.NEEDS_REVIEW}),
    S.PAID: frozenset({S.PROCESSING, S.CANCELLED, S.NEEDS_REVIEW, S.REFUNDED}),
    S.NEEDS_REVIEW: frozenset({S.PROCESSING, S.CANCELLED, S.REFUNDED}),
    S.PROCESSING: frozenset({S.SHIPPED, S.CANCELLED, S.REFUNDED}),
    S.SHIPPED: frozenset({S.DELIVERED, S.REFUNDED}),
    S.DELIVERED: frozenset({S.COMPLETED, S.REFUNDED}),
    S.COMPLETED: frozenset({S.REFUNDED}),
    S.EXPIRED: frozenset({S.PAID, S.NEEDS_REVIEW}),  # late payment
    S.CANCELLED: frozenset({S.NEEDS_REVIEW}),  # late payment
    S.REFUNDED: frozenset(),
}


class InvalidTransition(ValueError):
    pass


def transition(current: OrderStatus, target: OrderStatus) -> OrderStatus:
    if target not in TRANSITIONS[current]:
        raise InvalidTransition(f"order cannot move from {current} to {target}")
    return target
