"""Strip secrets and personal data before anything is logged or audited."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Final

REDACTED: Final = "[redacted]"

_SECRET_KEY = re.compile(
    r"password|passwd|secret|token|authorization|cookie|signature|server_?key|api_?key"
    r"|private_?key|card|cvv|cvc|(^|_)pan($|_)|(^|_)otp($|_)|totp|recovery",
    re.IGNORECASE,
)
_PII_KEY = re.compile(r"e?mail|phone|address|recipient|full_?name", re.IGNORECASE)
_EMAIL = re.compile(r"([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
_LONG_DIGITS = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")  # card-like runs


def _scrub_text(text: str) -> str:
    return _LONG_DIGITS.sub(REDACTED, _EMAIL.sub(r"\1***@\2", text))


def redact(value: Any, key: str = "") -> Any:
    """Return a redacted deep copy of JSON-like data. The input is not modified."""
    if key and _SECRET_KEY.search(key):
        return REDACTED
    if isinstance(value, Mapping):
        return {str(k): redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(item, key) for item in value]
    if isinstance(value, str):
        if key and _PII_KEY.search(key):
            return _scrub_text(value) if _EMAIL.search(value) else REDACTED
        return _scrub_text(value)
    return value
