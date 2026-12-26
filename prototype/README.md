# LABEL 01: fashion store platform (work in progress)

Built from the commerce platform blueprint. **This is not yet a running online
shop and cannot take orders or money.** "LABEL 01", every product, price, stock
figure, voucher, delivery fee and the 11% tax figure are invented sample data.

Review preview (private to the owner until shared):
<https://claude.ai/artifact/3tHJchDoELbKzV9Lgz4tWW>

## What exists

| Part | State |
|---|---|
| Money, pricing, vouchers, order and payment states, roles, passwords, tokens, TOTP, secret encryption, log redaction | Built in Python, unit tested |
| PostgreSQL schema (72 tables; stock, voucher, expiry, webhook and refund functions) | Built, tested on PostgreSQL 16 including concurrency |
| Redis rate limiter script | Built and tested, not attached to any endpoint |
| Demo seed data and a backup restore drill | Built and run |
| Midtrans and Xendit webhook checks | Written from their documentation, **not tested against either sandbox** |
| Storefront and admin preview | React prototype that runs entirely in the browser, with no server |
| HTTP API (FastAPI), login and sessions, background worker, emails, uploads | **Not built** |
| Next.js storefront and admin | **Not built** |
| 3D / 360° viewer, marketing pixels, content pages | **Not built** |

See [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) for the phases, the open
decisions and what blocks going live.

## Layout

    backend/app/             domain rules and payment adapters
    backend/migrations/sql/  database schema (up and down)
    backend/seeds/           reference.sql (roles, languages), demo.sql (sample shop)
    backend/scripts/         restore_drill.sh
    backend/tests/           unit and database tests
    preview/src/             the browser preview
    preview/tests/           browser journeys, and a check that preview and server rules agree
    preview/screenshots/     ten pages at 360, 768 and 1280 px

## Requirements

- Python 3.12 or later with `pydantic`, `cryptography`, `pytest` (and `mypy` for type checks)
- PostgreSQL 16 with `psql`, `pg_dump` and `pg_restore`; Redis
- For the preview: Node 22, and the packages in `preview/package.json`
- For the browser journeys: Playwright for Python and Google Chrome

## Backend

    cd backend
    python3 -m pip install "pydantic>=2.11" "cryptography>=46" pytest mypy
    export TEST_DATABASE_URL=postgresql://USER:PASSWORD@127.0.0.1:5432/postgres
    export TEST_REDIS_URL=redis://127.0.0.1:6379/15
    python3 -m pytest
    python3 -m mypy

The database role in `TEST_DATABASE_URL` must be allowed to create databases:
each test gets its own and drops it. Without the two variables, those tests are
skipped, so check the pass count. The Redis tests write to the database named in
`TEST_REDIS_URL`; use one that holds nothing you care about.

### Load a database

    createdb shop
    psql -v ON_ERROR_STOP=1 -d shop -f migrations/sql/0001_initial.up.sql
    psql -v ON_ERROR_STOP=1 -d shop -f seeds/reference.sql
    psql -v ON_ERROR_STOP=1 -d shop -f seeds/demo.sql    # review and development only

`demo.sql` refuses to run on a database that already has a shop. Neither file
creates a user account or a password.

## Preview

    cd preview
    npm install
    npm run build        # writes dist/
    npm run typecheck
    npm run serve        # http://127.0.0.1:8765/index.html

No lockfile is included: packages could not be downloaded where this was built,
so it used already-installed copies of the versions in `package.json`.
`src/types/react-shim.d.ts` stands in for `@types/react` for the same reason;
delete it if you add `@types/react`.

The fonts in `src/fonts/` are Archivo Black and DM Sans, under the SIL Open Font
License (texts beside them). The 3D view uses WebGL; the journeys turn on
Chrome's software renderer, so they also run without a graphics card.

With `npm run serve` running:

    python3 tests/journeys.py            # 28 journeys at 360 and 1280 px
    python3 tests/parity.py              # same prices and rules as the Python code

### Trying the preview

- Admin: "See the admin area" at the bottom of any store page. There is **no
  login**, so anyone you share the preview with can open it.
- Payments are simulated with buttons on the order page.
- "Preview controls" at the top restores the sample data or forces a slow or
  failed catalog.
- Vouchers: `SELAMATDATANG` (10%, first order, from Rp300,000), `HEMAT50`
  (Rp50,000 off from Rp500,000), `ATASAN15` (15% off tops), `ONGKIRGRATIS`
  (free delivery from Rp250,000, up to Rp25,000), `LEBARAN26` (expired on
  purpose).
- Changes are kept only in your own browser. Do not type real personal data.

## Deployment

There is nothing to deploy to a server yet: the API and the Next.js apps are not
built. The preview is static files and can be hosted anywhere that serves them,
but it is a review tool, not a shop. Server deployment steps arrive with the API
(see the plan, milestone M1) and will be added to [OPERATIONS.md](OPERATIONS.md).
