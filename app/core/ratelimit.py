from datetime import timedelta

from fastapi import HTTPException, Request
from sqlalchemy import delete, func, literal_column
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, SessionLocal, now


class RateLimit(Base):
    __tablename__ = "rate_limits"

    key: Mapped[str] = mapped_column(primary_key=True)
    window_start: Mapped[int] = mapped_column(primary_key=True)
    count: Mapped[int] = mapped_column(default=1)


async def hit(key: str, limit: int, seconds: int) -> None:
    """Counts in its own transaction, so a rolled back request still counts."""
    window = int(now().timestamp()) // seconds * seconds
    async with SessionLocal() as db, db.begin():
        q = insert(RateLimit).values(key=key, window_start=window, count=1)
        count = await db.scalar(
            q.on_conflict_do_update(
                index_elements=["key", "window_start"], set_={"count": literal_column("rate_limits.count") + 1}
            ).returning(RateLimit.count)
        )
    if count and count > limit:
        raise HTTPException(429)


async def sweep() -> None:
    async with SessionLocal() as db, db.begin():
        old = func.extract("epoch", func.now() - timedelta(days=1))
        await db.execute(delete(RateLimit).where(RateLimit.window_start < old))


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "-"
