"""In-memory provider for tests and local development. Never enabled in production.

It signs its notifications with HMAC over the timestamp and raw body, so tests
can exercise forgery, replay and duplicate delivery without a real account.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from collections.abc import Mapping
from dataclasses import dataclass

from app.integrations.payments.base import (
    MAX_WEBHOOK_BYTES,
    Notification,
    WebhookRejected,
    header,
)
from app.modules.payments.processing import ConfirmedStatus
from app.modules.payments.states import PaymentStatus

REPLAY_WINDOW_SECONDS = 300


@dataclass
class _Record:
    amount_minor: int
    currency: str
    status: PaymentStatus


class SandboxProvider:
    name = "sandbox"

    def __init__(self, secret: bytes) -> None:
        if len(secret) < 32:
            raise ValueError("sandbox secret must be at least 32 bytes")
        self._secret = secret
        self._payments: dict[str, _Record] = {}
        self._by_key: dict[str, str] = {}

    def create_payment(
        self, reference: str, amount_minor: int, currency: str, idempotency_key: str
    ) -> str:
        existing = self._by_key.get(idempotency_key)
        if existing is not None:
            record = self._payments[existing]
            if existing != reference or record.amount_minor != amount_minor:
                raise ValueError("idempotency key reused with different parameters")
            return existing
        self._payments[reference] = _Record(amount_minor, currency, PaymentStatus.PENDING)
        self._by_key[idempotency_key] = reference
        return reference

    def settle(self, reference: str, status: PaymentStatus) -> None:
        self._payments[reference].status = status

    def get_status(self, reference: str) -> ConfirmedStatus:
        record = self._payments[reference]
        return ConfirmedStatus(reference, record.status, record.amount_minor, record.currency)

    def _sign(self, timestamp: str, body: bytes) -> str:
        return hmac.new(self._secret, timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()

    def build_webhook(self, reference: str, now: int) -> tuple[bytes, dict[str, str]]:
        body = json.dumps({"event_id": secrets.token_hex(8), "reference": reference}).encode()
        return body, {
            "x-sandbox-timestamp": str(now),
            "x-sandbox-signature": self._sign(str(now), body),
        }

    def verify_webhook(self, raw_body: bytes, headers: Mapping[str, str], now: int) -> Notification:
        if len(raw_body) > MAX_WEBHOOK_BYTES:
            raise WebhookRejected("body too large")
        timestamp = header(headers, "x-sandbox-timestamp") or ""
        given = header(headers, "x-sandbox-signature") or ""
        if not timestamp.isascii() or not timestamp.isdigit():
            raise WebhookRejected("bad timestamp")
        if not hmac.compare_digest(self._sign(timestamp, raw_body).encode(), given.encode()):
            raise WebhookRejected("bad signature")
        if abs(now - int(timestamp)) > REPLAY_WINDOW_SECONDS:
            raise WebhookRejected("outside replay window")
        data = json.loads(raw_body)
        return Notification(self.name, data["event_id"], data["reference"])
