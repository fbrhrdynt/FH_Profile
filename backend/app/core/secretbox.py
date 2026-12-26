"""Encryption at rest for provider credentials entered in admin.

AES-256-GCM. The key comes from the environment or a secret manager, never
from the database. ``context`` is authenticated, so a ciphertext copied to a
different provider or environment row will not decrypt.
"""

from __future__ import annotations

import os
from typing import Final

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_VERSION: Final = b"\x01"
_NONCE: Final = 12


class DecryptionFailed(Exception):
    pass


class SecretBox:
    def __init__(self, keys: dict[int, bytes], active_key_id: int) -> None:
        if active_key_id not in keys:
            raise ValueError("active key id is not in the key set")
        for key_id, key in keys.items():
            if not 0 <= key_id <= 255 or len(key) != 32:
                raise ValueError("keys need an id in 0..255 and exactly 32 bytes")
        self._keys = dict(keys)
        self._active = active_key_id

    def seal(self, plaintext: str, context: str) -> bytes:
        nonce = os.urandom(_NONCE)
        sealed = AESGCM(self._keys[self._active]).encrypt(
            nonce, plaintext.encode(), context.encode()
        )
        return _VERSION + bytes([self._active]) + nonce + sealed

    def open(self, blob: bytes, context: str) -> str:
        if len(blob) < 2 + _NONCE + 16 or blob[:1] != _VERSION:
            raise DecryptionFailed("unrecognised ciphertext")
        key = self._keys.get(blob[1])
        if key is None:
            raise DecryptionFailed("unknown key id")
        nonce, sealed = blob[2 : 2 + _NONCE], blob[2 + _NONCE :]
        try:
            return AESGCM(key).decrypt(nonce, sealed, context.encode()).decode()
        except InvalidTag as error:
            raise DecryptionFailed("authentication failed") from error


def mask(secret: str) -> str:
    """What admin screens show. The stored value is never sent back."""
    return "••••" + secret[-4:] if len(secret) >= 12 else "••••"
