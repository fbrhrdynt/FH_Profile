"""WebAuthn. A passkey here always checks the person (fingerprint, face or device PIN), so it
stands in for password plus authenticator."""

import json
import uuid
from datetime import timedelta
from typing import Any, Literal
from urllib.parse import urlsplit

from fastapi import Request
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from webauthn import (
    base64url_to_bytes,
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    CredentialDeviceType,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.config import env
from app.core.errors import ShopError
from app.db import now
from app.modules.auth.models import AdminUser, AuthChallenge, Passkey
from app.modules.auth.service import open_session

Purpose = Literal["login", "confirm", "register"]
LIFETIME = timedelta(minutes=5)
LIMIT = 10
FAILED = "Passkey tidak dikenali. Coba lagi, atau masuk dengan password."


def origin() -> str:
    parts = urlsplit(env().base_url)
    return f"{parts.scheme}://{parts.netloc}"


def rp_id() -> str:
    return env().passkey_domain or urlsplit(env().base_url).hostname or ""


async def of_user(db: AsyncSession, user_id: uuid.UUID) -> list[Passkey]:
    return list(await db.scalars(select(Passkey).where(Passkey.user_id == user_id).order_by(Passkey.created_at)))


async def _remember(db: AsyncSession, purpose: Purpose, challenge: bytes, user_id: uuid.UUID | None) -> str:
    row = AuthChallenge(purpose=purpose, challenge=challenge, user_id=user_id, expires_at=now() + LIFETIME)
    db.add(row)
    await db.commit()
    return str(row.id)


async def _take(db: AsyncSession, purpose: Purpose, ceremony: str, user_id: uuid.UUID | None) -> bytes:
    try:
        key = uuid.UUID(ceremony)
    except ValueError:
        raise ShopError(FAILED) from None
    q = delete(AuthChallenge).where(
        AuthChallenge.id == key,
        AuthChallenge.purpose == purpose,
        AuthChallenge.user_id.is_not_distinct_from(user_id),
        AuthChallenge.expires_at > now(),
    )
    challenge = await db.scalar(q.returning(AuthChallenge.challenge))
    await db.commit()
    if challenge is None:
        raise ShopError("Permintaan passkey sudah kedaluwarsa. Coba lagi.")
    return challenge


async def ask(db: AsyncSession, purpose: Purpose, user: AdminUser | None = None) -> dict[str, Any]:
    allowed = [PublicKeyCredentialDescriptor(id=p.credential_id) for p in await of_user(db, user.id)] if user else None
    options = generate_authentication_options(
        rp_id=rp_id(), allow_credentials=allowed, user_verification=UserVerificationRequirement.REQUIRED
    )
    ceremony = await _remember(db, purpose, options.challenge, user.id if user else None)
    return {"ceremony": ceremony, "options": json.loads(options_to_json(options))}


async def answer(
    db: AsyncSession, purpose: Purpose, ceremony: str, credential: dict[str, Any], user: AdminUser | None = None
) -> AdminUser:
    challenge = await _take(db, purpose, ceremony, user.id if user else None)
    try:
        raw_id = base64url_to_bytes(str(credential.get("rawId", "")))
        key = await db.scalar(select(Passkey).where(Passkey.credential_id == raw_id).with_for_update())
        if key is None or (user and key.user_id != user.id):
            raise ShopError(FAILED)
        done = verify_authentication_response(
            credential=credential,
            expected_challenge=challenge,
            expected_rp_id=rp_id(),
            expected_origin=origin(),
            credential_public_key=key.public_key,
            credential_current_sign_count=key.sign_count,
            require_user_verification=True,
        )
    except (WebAuthnException, ValueError):
        raise ShopError(FAILED) from None
    owner = await db.get(AdminUser, key.user_id)
    if owner is None or not owner.is_active:
        raise ShopError(FAILED)
    key.sign_count, key.last_used_at = done.new_sign_count, now()
    await db.flush()
    return owner


async def login(db: AsyncSession, request: Request, ceremony: str, credential: dict[str, Any]) -> str:
    user = await answer(db, "login", ceremony, credential)
    token = open_session(db, request, user)
    await db.commit()
    return token


async def offer(db: AsyncSession, user: AdminUser, shop_name: str) -> dict[str, Any]:
    mine = await of_user(db, user.id)
    if len(mine) >= LIMIT:
        raise ShopError("Sudah ada 10 passkey. Hapus yang tidak dipakai dulu.")
    options = generate_registration_options(
        rp_id=rp_id(),
        rp_name=shop_name,
        user_id=user.id.bytes,
        user_name=user.email,
        exclude_credentials=[PublicKeyCredentialDescriptor(id=p.credential_id) for p in mine],
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED, user_verification=UserVerificationRequirement.REQUIRED
        ),
    )
    ceremony = await _remember(db, "register", options.challenge, user.id)
    return {"ceremony": ceremony, "options": json.loads(options_to_json(options))}


async def register(db: AsyncSession, user: AdminUser, ceremony: str, credential: dict[str, Any], name: str) -> Passkey:
    challenge = await _take(db, "register", ceremony, user.id)
    try:
        done = verify_registration_response(
            credential=credential,
            expected_challenge=challenge,
            expected_rp_id=rp_id(),
            expected_origin=origin(),
            require_user_verification=True,
        )
    except (WebAuthnException, ValueError):
        raise ShopError("Passkey belum tersimpan. Coba sekali lagi.") from None
    if await db.scalar(select(func.count()).where(Passkey.credential_id == done.credential_id)):
        raise ShopError("Passkey ini sudah terdaftar.")
    key = Passkey(
        user_id=user.id,
        credential_id=done.credential_id,
        public_key=done.credential_public_key,
        sign_count=done.sign_count,
        name=name.strip()[:60] or "Passkey",
        synced=done.credential_device_type == CredentialDeviceType.MULTI_DEVICE,
    )
    db.add(key)
    await db.flush()
    return key
