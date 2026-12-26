import secrets
import uuid
from datetime import timedelta

import pyotp
from fastapi import Request
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ShopError
from app.core.ratelimit import client_ip
from app.core.security import check_password, decrypt, encrypt, hash_password, new_token, token_hash
from app.db import now
from app.modules.auth.models import AdminSession, AdminUser, RecoveryCode

IDLE = timedelta(minutes=30)
LONGEST = timedelta(hours=12)
SETUP_LIFETIME = timedelta(hours=48)
CONFIRM_WINDOW = timedelta(minutes=5)
LOGIN_WINDOW = timedelta(minutes=10)
WRONG = "Email, password, atau kode salah."


async def invite(db: AsyncSession, email: str, role: str) -> str:
    """A one-time setup link token. Password and authenticator are set by the person, never here."""
    token = new_token()
    user = await db.scalar(select(AdminUser).where(AdminUser.email == email.lower()))
    if user is None:
        user = AdminUser(email=email.lower(), role=role)
        db.add(user)
    user.setup_token_hash, user.setup_expires_at = token_hash(token), now() + SETUP_LIFETIME
    await db.commit()
    return token


async def by_setup_token(db: AsyncSession, token: str) -> AdminUser | None:
    q = select(AdminUser).where(AdminUser.setup_token_hash == token_hash(token), AdminUser.setup_expires_at > now())
    return await db.scalar(q.with_for_update())


def pending_secret(user: AdminUser) -> str:
    if user.totp_secret_enc is None:
        user.totp_secret_enc = encrypt(pyotp.random_base32())
    return decrypt(user.totp_secret_enc)


def accept_code(user: AdminUser, code: str) -> bool:
    """Accepts one step of clock drift and never the same step twice."""
    if user.totp_secret_enc is None:
        return False
    totp = pyotp.TOTP(decrypt(user.totp_secret_enc))
    step = int(now().timestamp()) // 30
    for s in (step - 1, step, step + 1):
        if s > user.totp_last_step and secrets.compare_digest(totp.at(s * 30), code.strip().replace(" ", "")):
            user.totp_last_step = s
            return True
    return False


async def finish_setup(db: AsyncSession, user: AdminUser, password: str, code: str) -> list[str]:
    if len(password) < 12:
        raise ShopError("Password minimal 12 karakter.")
    if not accept_code(user, code):
        raise ShopError("Kode dari aplikasi authenticator belum cocok. Coba kode berikutnya.")
    user.password_hash = hash_password(password)
    user.setup_token_hash = user.setup_expires_at = None
    user.failed_logins, user.locked_until = 0, None
    await db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
    await db.execute(delete(AdminSession).where(AdminSession.user_id == user.id))
    codes = recovery_codes(db, user)
    await db.commit()
    return codes


async def login(db: AsyncSession, request: Request, email: str, password: str, code: str) -> str:
    q = select(AdminUser).where(AdminUser.email == email.strip().lower(), AdminUser.is_active)
    user = await db.scalar(q.with_for_update())
    ok = check_password(user.password_hash if user else None, password)
    if user is None:
        raise ShopError(WRONG)
    if user.locked_until and user.locked_until > now():
        raise ShopError("Terlalu banyak percobaan. Coba lagi beberapa menit lagi.")
    if ok:
        ok = accept_code(user, code) or await _use_recovery(db, user, code)
    if not ok:
        user.failed_logins += 1
        if user.failed_logins >= 5:
            user.locked_until = now() + timedelta(minutes=min(60, 2 ** (user.failed_logins - 4)))
        await db.commit()
        raise ShopError(WRONG)
    user.failed_logins, user.locked_until = 0, None
    token = open_session(db, request, user)
    await db.commit()
    return token


def open_session(db: AsyncSession, request: Request, user: AdminUser) -> str:
    token = new_token()
    db.add(
        AdminSession(
            token_hash=token_hash(token),
            user_id=user.id,
            last_seen_at=now(),
            expires_at=now() + LONGEST,
            ip=client_ip(request),
            user_agent=request.headers.get("user-agent", "")[:200],
        )
    )
    return token


async def _use_recovery(db: AsyncSession, user: AdminUser, code: str) -> bool:
    used = await db.execute(
        update(RecoveryCode)
        .where(
            RecoveryCode.user_id == user.id,
            RecoveryCode.code_hash == token_hash(code.strip().lower()),
            RecoveryCode.used_at.is_(None),
        )
        .values(used_at=now())
        .returning(RecoveryCode.id)
    )
    return used.first() is not None


async def current(db: AsyncSession, token: str | None) -> AdminUser | None:
    if not token:
        return None
    s = await db.scalar(select(AdminSession).where(AdminSession.token_hash == token_hash(token)))
    t = now()
    if s is None or s.expires_at < t or s.last_seen_at < t - IDLE:
        return None
    if s.last_seen_at < t - timedelta(minutes=1):
        s.last_seen_at = t
        await db.commit()
    user = await db.get(AdminUser, s.user_id)
    return user if user and user.is_active else None


async def logout(db: AsyncSession, token: str) -> None:
    await db.execute(delete(AdminSession).where(AdminSession.token_hash == token_hash(token)))
    await db.commit()


async def session_of(db: AsyncSession, token: str | None) -> AdminSession | None:
    return await db.scalar(select(AdminSession).where(AdminSession.token_hash == token_hash(token or "")))


async def confirmed(db: AsyncSession, token: str | None, after_login: bool = False) -> bool:
    """Sensitive changes need fresh proof of identity, so a stolen session is not enough.

    `after_login` also accepts a login from the last few minutes. Only adding a passkey uses it."""
    s = await session_of(db, token)
    if s is None:
        return False
    if s.confirmed_at and s.confirmed_at > now() - CONFIRM_WINDOW:
        return True
    return after_login and s.created_at > now() - LOGIN_WINDOW


async def confirm_password(db: AsyncSession, user_id: uuid.UUID, token: str | None, password: str, code: str) -> None:
    q = select(AdminUser).where(AdminUser.id == user_id).with_for_update().execution_options(populate_existing=True)
    user = (await db.scalars(q)).one()
    if not check_password(user.password_hash, password) or not accept_code(user, code):
        raise ShopError("Password atau kode authenticator salah.")
    await mark_confirmed(db, token)


async def mark_confirmed(db: AsyncSession, token: str | None) -> None:
    if s := await session_of(db, token):
        s.confirmed_at = now()
    await db.commit()


def recovery_codes(db: AsyncSession, user: AdminUser) -> list[str]:
    codes = [f"{secrets.token_hex(3)}-{secrets.token_hex(3)}" for _ in range(8)]
    db.add_all(RecoveryCode(user_id=user.id, code_hash=token_hash(c)) for c in codes)
    return codes


async def renew_recovery_codes(db: AsyncSession, user: AdminUser) -> list[str]:
    await db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
    return recovery_codes(db, user)
