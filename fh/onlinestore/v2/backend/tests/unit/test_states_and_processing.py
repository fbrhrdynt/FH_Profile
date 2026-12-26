import pytest

from app.modules.orders.states import TRANSITIONS as ORDER_TRANSITIONS
from app.modules.orders.states import InvalidTransition, OrderStatus, transition
from app.modules.payments.processing import (
    ConfirmedStatus,
    LocalPayment,
    OtherPayments,
    Problem,
    Reservation,
    plan_update,
)
from app.modules.payments.states import Move, PaymentStatus, advance

P = PaymentStatus
O = OrderStatus


def plan(payment=P.PENDING, order=O.PENDING_PAYMENT, confirmed=P.PAID, *, others=OtherPayments(),
         amount=250_000, currency="IDR", reference="pay_1"):
    return plan_update(
        LocalPayment("pay_1", payment, 250_000, "IDR"),
        order,
        ConfirmedStatus(reference, confirmed, amount, currency),
        others=others,
    )


def test_order_cannot_skip_or_reverse():
    assert transition(O.PAID, O.PROCESSING) is O.PROCESSING
    for current, target in [(O.PENDING_PAYMENT, O.SHIPPED), (O.SHIPPED, O.PAID),
                            (O.REFUNDED, O.PAID)]:
        with pytest.raises(InvalidTransition):
            transition(current, target)
    assert set(ORDER_TRANSITIONS) == set(OrderStatus)


def test_payment_events_never_move_backwards():
    assert advance(P.PAID, P.PENDING).move is Move.STALE
    assert advance(P.PAID, P.EXPIRED).move is Move.STALE
    assert advance(P.PAID, P.PAID).move is Move.UNCHANGED
    assert advance(P.REFUNDED, P.PAID).move is Move.STALE


def test_late_money_is_accepted_and_flagged():
    step = advance(P.EXPIRED, P.PAID)
    assert step.move is Move.APPLY and step.late_payment


def test_paid_commits_the_reservation():
    result = plan()
    assert (result.payment_status, result.order_status, result.reservation) == (
        P.PAID, O.PAID, Reservation.COMMIT)
    assert result.notify == ("payment_confirmed",)


def test_applying_the_same_confirmation_twice_changes_nothing():
    again = plan(payment=P.PAID, order=O.PAID)
    assert not again.changed and again.reservation is Reservation.KEEP and not again.notify


@pytest.mark.parametrize("changes,problem", [
    (dict(amount=1), Problem.AMOUNT_MISMATCH),
    (dict(currency="USD"), Problem.CURRENCY_MISMATCH),
    (dict(reference="pay_2"), Problem.REFERENCE_MISMATCH),
])
def test_mismatches_change_nothing_and_alert_staff(changes, problem):
    result = plan(**changes)
    assert result.problem is problem and not result.changed
    assert (result.payment_status, result.order_status) == (P.PENDING, O.PENDING_PAYMENT)


def test_late_payment_on_expired_order_reserves_again():
    result = plan(payment=P.EXPIRED, order=O.EXPIRED)
    assert (result.order_status, result.reservation) == (O.PAID, Reservation.RESERVE_AND_COMMIT)


def test_late_payment_on_cancelled_order_needs_a_person():
    result = plan(payment=P.CANCELLED, order=O.CANCELLED)
    assert result.order_status is O.NEEDS_REVIEW and result.notify == ("staff_alert",)


def test_second_payment_for_a_paid_order_is_flagged():
    result = plan(order=O.PAID)
    assert result.order_status is O.PAID and result.reservation is Reservation.KEEP
    assert result.notify == ("staff_alert",)


def test_expiry_releases_stock_only_when_no_other_attempt_is_open():
    alone = plan(confirmed=P.EXPIRED)
    assert (alone.order_status, alone.reservation) == (O.EXPIRED, Reservation.RELEASE)
    retrying = plan(confirmed=P.EXPIRED, others=OtherPayments(open=True))
    assert (retrying.order_status, retrying.reservation) == (O.PENDING_PAYMENT, Reservation.KEEP)


def test_a_failed_attempt_keeps_the_order_open():
    result = plan(confirmed=P.FAILED)
    assert result.order_status is O.PENDING_PAYMENT and result.reservation is Reservation.KEEP


def test_refunding_a_duplicate_charge_keeps_the_order_paid():
    result = plan(P.PAID, O.PAID, P.REFUNDED, others=OtherPayments(paid=True))
    assert result.order_status is O.PAID and result.payment_status is P.REFUNDED


def test_a_full_refund_closes_the_order():
    assert plan(P.PAID, O.DELIVERED, P.REFUNDED).order_status is O.REFUNDED


def test_every_planned_order_change_is_a_legal_transition():
    for payment in PaymentStatus:
        for order in OrderStatus:
            for confirmed in PaymentStatus:
                for others in (OtherPayments(), OtherPayments(open=True), OtherPayments(paid=True)):
                    result = plan(payment, order, confirmed, others=others)
                    if result.order_status is not order:
                        assert result.order_status in ORDER_TRANSITIONS[order], (
                            payment, order, confirmed)
