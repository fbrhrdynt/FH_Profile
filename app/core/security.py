import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, MultiFernet

from app.config import env

_hasher = PasswordHasher()
# Verified against when the account does not exist, so both cases take the same time.
_DUMMY = _hasher.hash(secrets.token_hex(16))


def new_token() -> str:
    return secrets.token_urlsafe(24)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def sign(value: str, purpose: str) -> str:
    return hmac.new(env().app_secret_key.encode(), f"{purpose}:{value}".encode(), hashlib.sha256).hexdigest()


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def check_password(hashed: str | None, password: str) -> bool:
    try:
        return _hasher.verify(hashed or _DUMMY, password) and hashed is not None
    except (VerifyMismatchError, InvalidHashError):
        return False


def _box() -> MultiFernet:
    return MultiFernet([Fernet(k.strip()) for k in env().app_encryption_key.split(",")])


def encrypt(value: str) -> str:
    return _box().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return _box().decrypt(value.encode()).decode()
