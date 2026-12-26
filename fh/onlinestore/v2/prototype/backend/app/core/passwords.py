"""Argon2id password hashing (PHC string format) and password policy."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Final

from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id


@dataclass(frozen=True, slots=True)
class Argon2Params:
    memory_kib: int = 64 * 1024
    iterations: int = 3
    lanes: int = 4


DEFAULT_PARAMS: Final = Argon2Params()  # RFC 9106, second recommended option

MIN_LENGTH: Final = 10
MAX_LENGTH: Final = 128  # bounds hashing cost per request

# A starter list. Production should also check a breached-password corpus.
_COMMON: Final = frozenset(
    {
        "1234567890",
        "0123456789",
        "password123",
        "password1234",
        "qwerty12345",
        "iloveyou123",
        "admin12345",
        "sayang12345",
        "indonesia123",
        "rahasia1234",
    }
)

_PHC = re.compile(r"^\$argon2id\$v=19\$m=(\d+),t=(\d+),p=(\d+)\$")


class WeakPassword(ValueError):
    """The password does not meet policy. ``code`` is safe to show to users."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def check_policy(password: str, email: str | None = None) -> None:
    if len(password) < MIN_LENGTH:
        raise WeakPassword("too_short")
    if len(password) > MAX_LENGTH:
        raise WeakPassword("too_long")
    lowered = password.lower()
    if lowered in _COMMON or len(set(lowered)) < 4:
        raise WeakPassword("too_common")
    if email:
        local = email.split("@", 1)[0].lower()
        if len(local) >= 4 and local in lowered:
            raise WeakPassword("contains_email")


def hash_password(password: str, params: Argon2Params = DEFAULT_PARAMS) -> str:
    kdf = Argon2id(
        salt=os.urandom(16),
        length=32,
        iterations=params.iterations,
        lanes=params.lanes,
        memory_cost=params.memory_kib,
    )
    return kdf.derive_phc_encoded(password.encode("utf-8"))


def verify_password(password: str, encoded: str) -> bool:
    if len(password) > MAX_LENGTH:
        return False
    try:
        Argon2id.verify_phc_encoded(password.encode("utf-8"), encoded)
    except InvalidKey:
        return False
    return True


@lru_cache(maxsize=4)
def _decoy(params: Argon2Params) -> str:
    return hash_password(os.urandom(24).hex(), params)


def verify_login(password: str, encoded: str | None, params: Argon2Params = DEFAULT_PARAMS) -> bool:
    """Verify a login. An unknown account costs the same time as a known one."""
    if encoded is None:
        verify_password(password, _decoy(params))
        return False
    return verify_password(password, encoded)


def needs_rehash(encoded: str, params: Argon2Params = DEFAULT_PARAMS) -> bool:
    match = _PHC.match(encoded)
    if match is None:
        return True
    memory, iterations, lanes = (int(g) for g in match.groups())
    return (memory, iterations, lanes) != (params.memory_kib, params.iterations, params.lanes)
