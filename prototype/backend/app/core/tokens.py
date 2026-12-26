"""Opaque tokens (sessions, carts, resets, guest order access) and CSRF."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime


def new_token() -> tuple[str, str]:
    """Return ``(token, token_hash)``. Only the hash is ever stored."""
    token = secrets.token_urlsafe(32)  # 256 bits
    return token, token_hash(token)


def token_hash(token: str) -> str:
    # A fast hash is correct here: the input has 256 bits of entropy.
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def token_matches(token: str, stored_hash: str) -> bool:
    return hmac.compare_digest(token_hash(token), stored_hash)


def token_is_usable(expires_at: datetime, used_at: datetime | None, now: datetime) -> bool:
    """Single-use, short-lived tokens such as password reset links."""
    return used_at is None and now < expires_at


def csrf_token(server_key: bytes, session_id: str) -> str:
    """Bind a CSRF token to one session, so it cannot be replayed on another."""
    if len(server_key) < 32:
        raise ValueError("CSRF key must be at least 32 bytes")
    digest = hmac.new(server_key, b"csrf:" + session_id.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def csrf_valid(server_key: bytes, session_id: str, presented: str | None) -> bool:
    if not presented:
        return False
    return hmac.compare_digest(csrf_token(server_key, session_id).encode(), presented.encode())
