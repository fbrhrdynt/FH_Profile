"""Shared types for payment provider adapters."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

MAX_WEBHOOK_BYTES = 64 * 1024


class WebhookRejected(Exception):
    """Not authentic or not understandable. Respond 4xx and change nothing."""


@dataclass(frozen=True)
class Notification:
    provider: str
    event_id: str  # unique per real event; used to drop duplicates
    reference: str  # our payment reference


def header(headers: Mapping[str, str], name: str) -> str | None:
    wanted = name.lower()
    return next((v for k, v in headers.items() if k.lower() == wanted), None)
