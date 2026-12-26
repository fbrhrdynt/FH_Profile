"""python -m app.cli create-owner EMAIL   one-time link where the owner sets password and authenticator
python -m app.cli seed                  sample catalog (only into an empty one)"""

import asyncio
import sys

from app import models as models
from app.config import env
from app.db import SessionLocal, engine
from app.modules.auth.service import invite
from app.seed.run import seed


async def main() -> None:
    match sys.argv[1:]:
        case ["create-owner", email] if "@" in email:
            async with SessionLocal() as db:
                token = await invite(db, email, "owner")
            sys.stdout.write(f"{env().public_url}/admin/setup/{token}\nBerlaku 48 jam, sekali pakai.\n")
        case ["seed"]:
            async with SessionLocal() as db:
                sys.stdout.write(await seed(db) + "\n")
        case _:
            sys.stderr.write((__doc__ or "") + "\n")
            sys.exit(2)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
