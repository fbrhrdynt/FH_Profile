"""TOTP second factor (RFC 6238) with replay protection and recovery codes."""

from __future__ import annotations

import base64
import hmac
import os
import secrets
from typing import Final

from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP

from app.core.tokens import token_hash

STEP_SECONDS: Final = 30
DIGITS: Final = 6


def new_secret() -> bytes:
    return os.urandom(20)


def _totp(secret: bytes) -> TOTP:
    # SHA-1 is what authenticator apps implement; HMAC-SHA1 is still sound here.
    return TOTP(secret, DIGITS, SHA1(), STEP_SECONDS)


def code_at(secret: bytes, timestamp: int) -> str:
    return _totp(secret).generate(timestamp).decode()


def verify(secret: bytes, code: str, now: int, last_used_step: int | None = None) -> int | None:
    """Return the accepted time step, or ``None``.

    Accepts one step of clock drift each way. A step that was already used (or
    any earlier one) is refused, so an observed code cannot be replayed. Store
    the returned step as the new ``last_used_step``.
    """
    if len(code) != DIGITS or not code.isascii() or not code.isdigit():
        return None
    current = now // STEP_SECONDS
    for step in (current, current - 1, current + 1):
        if hmac.compare_digest(code_at(secret, step * STEP_SECONDS), code):
            if last_used_step is not None and step <= last_used_step:
                return None
            return step
    return None


def provisioning_uri(secret: bytes, account: str, issuer: str) -> str:
    return _totp(secret).get_provisioning_uri(account, issuer)


def secret_base32(secret: bytes) -> str:
    return base64.b32encode(secret).decode().rstrip("=")


def new_recovery_codes(count: int = 10) -> tuple[list[str], list[str]]:
    """Return ``(codes to show once, hashes to store)``."""
    codes = [f"{secrets.token_hex(5)}-{secrets.token_hex(5)}" for _ in range(count)]
    return codes, [token_hash(c) for c in codes]
