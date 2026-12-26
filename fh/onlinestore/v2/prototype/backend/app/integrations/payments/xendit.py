"""Xendit webhook authentication.

Xendit sends a static token in ``x-callback-token``
(https://docs.xendit.co/docs/integration-security). It does not sign the body,
so this proves only that the sender knows the token. Confirm status with Xendit
before changing an order. Payload mapping depends on which Xendit product is
chosen and is not implemented. NOT verified against a Xendit account.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Mapping

from app.integrations.payments.base import MAX_WEBHOOK_BYTES, WebhookRejected, header


def authenticate(raw_body: bytes, headers: Mapping[str, str], callback_token: str) -> str:
    """Return the event id of an authentic webhook, or raise."""
    if not callback_token:  # fail closed: an empty header must never match
        raise WebhookRejected("callback token is not configured")
    if len(raw_body) > MAX_WEBHOOK_BYTES:
        raise WebhookRejected("body too large")
    presented = header(headers, "x-callback-token") or ""
    if not hmac.compare_digest(presented.encode(), callback_token.encode()):
        raise WebhookRejected("bad callback token")
    return header(headers, "webhook-id") or hashlib.sha256(raw_body).hexdigest()
