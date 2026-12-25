import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey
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


class RecoveryCode(Row):
    __tablename__ = "recovery_codes"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("admin_users.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str]
    used_at: Mapped[datetime | None]
