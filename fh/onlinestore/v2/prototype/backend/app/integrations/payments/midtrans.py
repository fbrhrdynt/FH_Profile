"""Midtrans notification verification.

Written from the public documentation
(https://docs.midtrans.com/reference/handle-notifications):
``signature_key = SHA512(order_id + status_code + gross_amount + server_key)``.
NOT yet verified against a Midtrans sandbox account, so it is not production
ready. Status lookup, charge creation and refunds are M3 work.

``transaction_status`` is not part of the signature. Always confirm the status
with Midtrans before changing an order.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Final

from app.core.money import Money
from app.integrations.payments.base import MAX_WEBHOOK_BYTES, Notification, WebhookRejected
from app.modules.payments.states import PaymentStatus

_STATUS: Final = {
    "authorize": PaymentStatus.AUTHORIZED,
    "settlement": PaymentStatus.PAID,
    "pending": PaymentStatus.PENDING,
    "deny": PaymentStatus.FAILED,
    "failure": PaymentStatus.FAILED,
    "cancel": PaymentStatus.CANCELLED,
    "expire": PaymentStatus.EXPIRED,
    "refund": PaymentStatus.REFUNDED,
    "partial_refund": PaymentStatus.PARTIALLY_REFUNDED,
}


def map_status(transaction_status: str, fraud_status: str | None) -> PaymentStatus:
    if transaction_status == "capture":
        # A challenged card payment is not money yet.
        return PaymentStatus.PAID if fraud_status == "accept" else PaymentStatus.PENDING
    try:
        return _STATUS[transaction_status]
    except KeyError:
        raise WebhookRejected("unknown transaction_status") from None


def signature(order_id: str, status_code: str, gross_amount: str, server_key: str) -> str:
    return hashlib.sha512((order_id + status_code + gross_amount + server_key).encode()).hexdigest()


def verify_notification(raw_body: bytes, server_key: str) -> Notification:
    if not server_key:
        raise WebhookRejected("server key is not configured")
    if len(raw_body) > MAX_WEBHOOK_BYTES:
        raise WebhookRejected("body too large")
    try:
        data = json.loads(raw_body)
        order_id, status_code, gross, given = (
            data[k] for k in ("order_id", "status_code", "gross_amount", "signature_key")
        )
    except (ValueError, KeyError, TypeError):
        raise WebhookRejected("malformed notification") from None
    if not all(isinstance(v, str) for v in (order_id, status_code, gross, given)):
        raise WebhookRejected("malformed notification")

    expected = signature(order_id, status_code, gross, server_key)
    if not hmac.compare_digest(expected.encode(), given.lower().encode()):
        raise WebhookRejected("bad signature")

    try:
        Money.from_decimal_string(gross, "IDR")
    except ValueError:
        raise WebhookRejected("bad gross_amount") from None

    # Midtrans sends no event id. Build one from what makes an event distinct;
    # refund_amount keeps two different partial refunds apart.
    parts = [
        str(data.get(key, ""))
        for key in (
            "transaction_id",
            "order_id",
            "transaction_status",
            "status_code",
            "fraud_status",
            "gross_amount",
            "refund_amount",
        )
    ]
    event_id = hashlib.sha256(json.dumps(parts).encode()).hexdigest()
    return Notification("midtrans", event_id, order_id)
