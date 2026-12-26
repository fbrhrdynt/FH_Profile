"""Decide what a provider notification may change.

The caller has already (1) verified the notification and (2) claimed its event
id with a unique insert. It then asks the provider for the current status and
passes that *confirmed* answer here. The notification's own claim about status
is never trusted. The caller applies the plan in one database transaction.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.modules.orders.states import TRANSITIONS, OrderStatus
from app.modules.payments.states import Move, PaymentStatus, advance


class Reservation(StrEnum):
    KEEP = "keep"
    COMMIT = "commit"
    RELEASE = "release"
    RESERVE_AND_COMMIT = "reserve_and_commit"  # late payment: the hold is gone


class Problem(StrEnum):
    AMOUNT_MISMATCH = "amount_mismatch"
    CURRENCY_MISMATCH = "currency_mismatch"
    REFERENCE_MISMATCH = "reference_mismatch"


@dataclass(frozen=True)
class LocalPayment:
    reference: str  # our id, sent to the provider as the order reference
    status: PaymentStatus
    amount_minor: int
    currency: str


@dataclass(frozen=True)
class ConfirmedStatus:
    reference: str
    status: PaymentStatus
    amount_minor: int
    currency: str


@dataclass(frozen=True)
class OtherPayments:
    """The same order's other payment attempts."""

    open: bool = False  # one is still in flight
    paid: bool = False  # one already covers the order


@dataclass(frozen=True)
class Plan:
    payment_status: PaymentStatus
    order_status: OrderStatus
    reservation: Reservation = Reservation.KEEP
    changed: bool = False
    problem: Problem | None = None
    notify: tuple[str, ...] = ()


def plan_update(
    payment: LocalPayment,
    order: OrderStatus,
    confirmed: ConfirmedStatus,
    *,
    others: OtherPayments,
) -> Plan:
    unchanged = Plan(payment.status, order)
    for mismatch, problem in (
        (confirmed.reference != payment.reference, Problem.REFERENCE_MISMATCH),
        (confirmed.currency != payment.currency, Problem.CURRENCY_MISMATCH),
        (confirmed.amount_minor != payment.amount_minor, Problem.AMOUNT_MISMATCH),
    ):
        if mismatch:
            return Plan(payment.status, order, problem=problem, notify=("staff_alert",))

    step = advance(payment.status, confirmed.status)
    if step.move is not Move.APPLY:
        return unchanged

    new = step.status
    if new is PaymentStatus.PAID:
        if payment.status is PaymentStatus.DISPUTED:
            return Plan(new, order, changed=True, notify=("staff_alert",))
        if order is OrderStatus.PENDING_PAYMENT:
            # A pending order still holds its stock, even if this attempt had failed.
            return Plan(
                new, OrderStatus.PAID, Reservation.COMMIT, True, notify=("payment_confirmed",)
            )
        if order is OrderStatus.EXPIRED:
            # The caller moves to NEEDS_REVIEW if the stock can no longer be reserved.
            return Plan(
                new,
                OrderStatus.PAID,
                Reservation.RESERVE_AND_COMMIT,
                True,
                notify=("payment_confirmed",),
            )
        # Cancelled or already progressed: a person has to decide.
        review: OrderStatus = (
            OrderStatus.NEEDS_REVIEW if order is OrderStatus.CANCELLED else order
        )
        return Plan(new, review, changed=True, notify=("staff_alert",))

    if new in (PaymentStatus.FAILED, PaymentStatus.EXPIRED, PaymentStatus.CANCELLED):
        if order is not OrderStatus.PENDING_PAYMENT:
            return Plan(new, order, changed=True)
        # A failed attempt leaves the order open for another method. Expiry or
        # cancellation closes it, unless another attempt is still in flight.
        if new is PaymentStatus.FAILED or others.open or others.paid:
            return Plan(new, order, changed=True, notify=("payment_failed",))
        target = OrderStatus.EXPIRED if new is PaymentStatus.EXPIRED else OrderStatus.CANCELLED
        return Plan(new, target, Reservation.RELEASE, True)

    if new is PaymentStatus.REFUNDED:
        if others.paid:  # a duplicate charge was returned; the order stays paid
            return Plan(new, order, changed=True, notify=("refund_update",))
        if OrderStatus.REFUNDED in TRANSITIONS[order]:
            return Plan(new, OrderStatus.REFUNDED, changed=True, notify=("refund_update",))
        return Plan(new, order, changed=True, notify=("refund_update", "staff_alert"))
    if new is PaymentStatus.PARTIALLY_REFUNDED:
        return Plan(new, order, changed=True, notify=("refund_update",))
    if new is PaymentStatus.DISPUTED:
        return Plan(new, order, changed=True, notify=("staff_alert",))
    return Plan(new, order, changed=True)
