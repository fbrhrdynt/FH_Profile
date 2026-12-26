"""Housekeeping: expires unpaid orders, drops old carts and counters.

Runs inside the web process. A Postgres advisory lock keeps it to one runner when
several processes are up. `python -m app.worker` runs it on its own."""

import asyncio
import logging

from sqlalchemy import delete, text

from app import models
from app.core import ratelimit
from app.db import SessionLocal, engine, now
from app.modules.orders.service import expire_due

log = logging.getLogger("onlinestore.worker")
LOCK = 7203312
EVERY = 60


async def tick() -> None:
    async with engine.connect() as c:
        if not await c.scalar(text("select pg_try_advisory_lock(:k)"), {"k": LOCK}):
            return
        try:
            async with SessionLocal() as db:
                if n := await expire_due(db):
                    log.info("expired %s orders", n)
                await db.execute(delete(models.Cart).where(models.Cart.expires_at < now()))
                await db.execute(delete(models.AdminSession).where(models.AdminSession.expires_at < now()))
                await db.execute(delete(models.AuthChallenge).where(models.AuthChallenge.expires_at < now()))
                await db.execute(delete(models.CourierCache).where(models.CourierCache.expires_at < now()))
                await db.commit()
            await ratelimit.sweep()
        finally:
            await c.execute(text("select pg_advisory_unlock(:k)"), {"k": LOCK})


async def run() -> None:
    while True:
        try:
            await tick()
        except Exception:
            log.exception("housekeeping failed, retrying in %ss", EVERY)
        await asyncio.sleep(EVERY)


if __name__ == "__main__":
    asyncio.run(run())
