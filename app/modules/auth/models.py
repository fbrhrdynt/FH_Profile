import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Row

ROLES = ("owner", "manager", "staff")


class AdminUser(Row):
    __tablename__ = "admin_users"
    __table_args__ = (CheckConstraint("role in ('owner','manager','staff')", name="role"),)

    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str | None]
    totp_secret_enc: Mapped[str | None]
    totp_last_step: Mapped[int] = mapped_column(default=0)
    role: Mapped[str]
    is_active: Mapped[bool] = mapped_column(default=True)
    failed_logins: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None]
    setup_token_hash: Mapped[str | None] = mapped_column(unique=True)
    setup_expires_at: Mapped[datetime | None]


class AdminSession(Row):
    __tablename__ = "admin_sessions"

    token_hash: Mapped[str] = mapped_column(unique=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("admin_users.id", ondelete="CASCADE"))
    last_seen_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    ip: Mapped[str]
    user_agent: Mapped[str]
    confirmed_at: Mapped[datetime | None]  # last time the person proved who they are again


class Passkey(Row):
    __tablename__ = "passkeys"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("admin_users.id", ondelete="CASCADE"), index=True)
    credential_id: Mapped[bytes] = mapped_column(unique=True)
    public_key: Mapped[bytes]
    sign_count: Mapped[int] = mapped_column(BigInteger)
    name: Mapped[str]
    synced: Mapped[bool]
    last_used_at: Mapped[datetime | None]


class AuthChallenge(Row):
    """One WebAuthn ceremony. Deleted when answered, so an answer works once."""

    __tablename__ = "auth_challenges"

    purpose: Mapped[str]
    challenge: Mapped[bytes]
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(index=True)


class RecoveryCode(Row):
    __tablename__ = "recovery_codes"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("admin_users.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str]
    used_at: Mapped[datetime | None]
