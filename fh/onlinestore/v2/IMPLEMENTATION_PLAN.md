# Implementation Plan: fashion and lifestyle commerce platform

Status: M0 (discovery) work is done; your review of the preview is outstanding. Primary instruction: `00_MASTER_BRIEF.md`. Updated 2026-12-26.

## Progress on 2026-12-26

Done and checked:

- Domain rules and the PostgreSQL schema: 129 tests, including concurrency, on PostgreSQL 16 and Redis. Type check clean.
- Demo seed data and a backup restore drill on that data.
- Browser preview of store and admin: 22 journeys at 360 and 1280 px pass; its prices and rules match the Python code on 5,000 random carts.

Not done: everything from M1 on. Payment notification checks have not been tried against a provider. `README.md` lists what exists; `SECURITY.md` lists what is missing before launch.

## 1. What can be built and verified right now

This workspace has no package downloads and no server that stays online. That limits this first round.

| Available | Missing (cannot be installed in this session) |
|---|---|
| Python 3.13, Pydantic 2, pytest, cryptography | FastAPI, SQLAlchemy, Alembic, any PostgreSQL or Redis Python client |
| PostgreSQL 16, Redis 7 | Next.js, next-intl, React Hook Form |
| Node 22, React 19, TypeScript, esbuild | Three.js, React Three Fiber |
| Playwright with Chrome | Vitest, Testing Library |

The stack in the brief is marked non-negotiable, so nothing is substituted for it. This round delivers only work that carries over to that stack:

1. This plan.
2. A framework-free Python domain core (money, pricing, promotions, state machines, webhook checks, auth primitives) with tests. FastAPI services will call it.
3. The PostgreSQL schema as plain SQL, tested on a real PostgreSQL 16. It becomes Alembic revision `0001`.
4. A clickable **review preview** of the store and admin (React and TypeScript, demo data, runs entirely in the browser). It is for judging design and flows. It is not the product.

## 2. Requirements, grouped, with the phase that delivers each

| Area | Requirements (source doc) | Phase |
|---|---|---|
| Discovery | Home, collections, search with autocomplete, filters, sort, SEO URLs (01, 06, 08) | M2 |
| Product | Variants with stock, gallery, size guide, related "complete the look" (01) | M2 |
| 3D / 360 | Lazy, opt-in, poster fallback, reduced motion, never blocks purchase (01, 06) | M5 |
| Cart and checkout | Guest cart, server recalculation, idempotent checkout, vouchers (01, 07) | M3 |
| Payments | Provider adapter, verified webhooks, state machine, reconciliation (04, 07) | M3, M6 |
| Inventory | Atomic reservation, expiry, movements with reason (03, 07) | M3 |
| Accounts | Register, verify email, reset, addresses, orders, deletion (01) | M1, M3 |
| Admin | Catalog, orders, fulfilment, refunds, vouchers, shipping, CMS, theme, staff (01, 11) | with each slice, completed in M4 |
| Security | Argon2id, MFA, RBAC, CSRF, rate limits, audit, upload checks (05) | M1 onward, reviewed M6 |
| Languages | `id-ID` and `en`, `/id` and `/en` routes, fallback (01) | M2 |
| Marketing | Consent, UTM, GA4, Meta, TikTok, event ids (08) | M5 |
| Quality | pytest, Vitest, Playwright, 360/768/1280, load and restore drills (09) | every phase, M6 |

## 3. Architecture review

The overall shape is sound and is kept: a modular monolith, FastAPI behind Next.js, PostgreSQL as the authority, Redis, a worker, and object storage with a CDN.

### 3.1 Gaps and contradictions found

| # | Finding | Proposed resolution |
|---|---|---|
| 1 | ISO 4217 gives IDR two decimals, but the brief treats whole rupiah as the minor unit, and gateways bill whole rupiah. | One exponent table in code: IDR = 0 by store convention. Adapters convert strings such as `"10000.00"` explicitly. |
| 2 | Rounding is not defined. | Integers only. Percentage discounts round down. Order discounts are split across lines by largest remainder, so partial refunds add up exactly. |
| 3 | The data model has no link between products and categories, although filtering and coupon scopes need one. | Add `product_categories`. |
| 4 | Returns (07) have no tables or endpoints. | Add `return_requests` and `return_items`, with customer and admin endpoints. |
| 5 | Also missing: reset and verification tokens, email outbox with delivery status, slug redirects, UTM attribution, theme version history. | Add them in revision `0001`. |
| 6 | Order states are never defined; only payment states are. | State machines in 3.3. |
| 7 | A payment can succeed **after** its reservation expired and the stock was sold. | Try to reserve again. If that fails, mark the order `needs_review`, alert staff and offer a refund. |
| 8 | The payment provider call can fail after order and reservation are saved. | Keep the order pending, retry with the same idempotency key, and let expiry clean up. |
| 9 | Stock hold time versus payment window is undecided. A 24-hour virtual account would lock stock for a day. | Per-method expiry (QRIS 15 min, VA 2 h). Reservation = expiry + 10 min grace. |
| 10 | Webhooks prove less than they seem (details in section 6). Midtrans also sends no event id, but the model requires a unique `provider_event_id`. | Treat a webhook as a prompt to query the provider's status API. Build the event id from transaction id, status and amount. |
| 11 | Admin must enter and rotate provider credentials (07, 11), but secrets may not be stored in plain form (00, 05). | AES-256-GCM encrypted rows with the key held in the environment. Write-only API, masked display. |
| 12 | Role lists differ: 05 has "operations", 11 has "marketing manager". | Use the seven roles in 11. Add "operations" only if you want it. |
| 13 | When is coupon usage consumed? | Held at checkout, consumed when paid, released on expiry or cancel. |
| 14 | "Popularity" sort has no metric. | Units in paid orders over the last 30 days. |
| 15 | Guest order status needs a "secure access token" with no design. | 256-bit random token, only its hash stored, sent by email, rate limited. |
| 16 | 12 suggests installing third-party design skills. | Not installed. It needs your approval and package access. |

### 3.2 Choices inside the mandated stack

- **SQLAlchemy 2 in sync mode with psycopg 3.** Row locks and transactions are easier to reason about, and FastAPI runs sync routes in a thread pool.
- **RQ worker plus a transactional outbox table.** Emails and follow-ups are written in the same transaction as the order change, so none are lost on restart.
- **CSS Modules with CSS custom properties** as tokens, so the theme editor overrides variables and never injects CSS.
- **One origin** behind a reverse proxy (`/api/v1`), server-side sessions in `HttpOnly; Secure; SameSite=Lax` cookies, CSRF token on every mutation. No CORS surface.
- **MFA mandatory for every staff role**, not only the owner.
- **PostgreSQL full-text search** (`indonesian` and `simple` configurations) with `pg_trgm` for autocomplete. No search server at launch.
- **Vertical slices:** each phase ships its own admin screens, so M2 products are manageable without waiting for M4.

### 3.3 State machines

- **Order:** `pending_payment → paid → processing → shipped → delivered → completed`. Side exits: `expired`, `cancelled`, `needs_review`, `refunded`.
- **Payment** (07): `created, pending, authorized, paid, failed, expired, cancelled, partially_refunded, refunded, disputed`. Events never move a payment backwards. A late `paid` after `expired` is accepted and flagged, because money moved.
- **Reservation:** `active → committed | released | expired`.

## 4. Decisions needed from you

Work continues on the provisional default. **Bold rows block going live.**

| Decision | Provisional default | Needed by |
|---|---|---|
| **Brand name, logo, colours** | Placeholder "LABEL 01", editorial contemporary | M2 |
| **Real product photography** | Drawn illustrations in the preview only | M2 |
| Market, currency, timezone | Indonesia, IDR, Asia/Jakarta | M1 |
| Default language | `id-ID`, `en` second | M2 |
| **Legal entity and merchant account** | none | M3 sandbox, M6 live |
| Payment provider | Midtrans first, adapter keeps Xendit possible | M3 |
| Shipping | Manual zone rates; aggregator later | M3 |
| **Tax (PPN)** | Prices shown tax-inclusive, rate configurable | M3 |
| **Return and refund policy** | 7 days, unused, tags on | M3 |
| **Email provider** | SMTP adapter, no vendor chosen | M1 |
| **Hosting, domain, object storage** | One VPS with managed PostgreSQL, S3-compatible storage | M1 |
| Coupon stacking | One coupon; automatic free shipping may combine with it | M3 |
| Credential handling | Finding 11 | M4 |
| 3D assets | None; viewer stays hidden without a model | M5 |

## 5. Design direction (revised 2026-12-26 after your review)

The first editorial direction (serif headlines, cotton neutrals, square corners) read as stiff. The preview now uses a lively one built around a washing line:

- **Signature:** garments hang from a line in the hero and swing with a breeze, with page scrolling, and when brushed or pulled. Tapping one opens it.
- **Palette:** indigo, marigold, pink and mint. Every text pair is checked for WCAG AA, and all colours stay editable in the admin theme screen.
- **Type:** Archivo Black for headlines, DM Sans for everything else, both served with the site.
- **Motion that answers a touch:** colour changes dip the garment in dye, adding to the bag flies the garment there, a paid order gets a stamp.
- **3D:** a turnable view made from the product drawing, loaded only when asked for, and labelled as such. A viewer for real product models is still phase M5.
- **Calm when wanted:** motion follows the device's reduced-motion setting and has a stop button on the home page.

This departs from the brief's advice to keep animation and hero effects restrained, at your request. Checkout stays plain so that motion never gets between a shopper and paying. A reference-site moodboard still waits for your brand input.

## 6. Providers

### Payments

| | Midtrans | Xendit |
|---|---|---|
| Listed fees | QRIS 0.7%, VA IDR 4,000, cards 2.9% + IDR 2,000 | Method fee plus IDR 4,000 processing fee; bank VAs listed at IDR 9,000 |
| Fixed cost | No setup or subscription fee | USD 50 monthly minimum after the first month |
| Webhook check | SHA-512 over `order_id + status_code + gross_amount + server key` | Static token in `x-callback-token`; body is not signed |

Sources: [Midtrans pricing](https://midtrans.com/pricing), [Xendit pricing](https://www.xendit.co/en/pricing/), [Xendit pricing policy](https://help.xendit.co/hc/en-us/articles/59516240127129-Xendit-Pricing-Policy), [Midtrans signature](https://docs.midtrans.com/reference/handle-notifications), [Xendit webhook security](https://docs.xendit.co/docs/integration-security). Confirm fees and eligibility in your own contract.

**Recommendation:** start with Midtrans and its hosted payment page, which keeps card data off your servers. Neither webhook check covers the whole message (Midtrans does not hash `transaction_status`), so the server confirms status with the provider before marking anything paid. Midtrans also [advises](https://docs.midtrans.com/reference/best-practices-to-handle-notification) answering within 5 seconds and expecting duplicates and out-of-order delivery.

### Shipping

Manual zone and weight rates first (07 requires them). [Biteship](https://biteship.com/en/product/api) is the first aggregator to evaluate for live courier rates, booking and tracking; [RajaOngkir (Komerce)](https://rajaongkir.com/docs/introduction/intro) is the alternative.

## 7. Legal note that affects the schedule

Indonesia's personal data law (27/2022) is in force, and its implementing regulation, GR 33/2026, takes effect on **16 January 2027** ([Rödl](https://www.roedl.com/en/insights/major-data-privacy-development-indonesia-enacts-implementing-regulation-for-the-pdp-law-gr33-2026/), [RSM](https://www.rsm.global/indonesia/sites/default/files/media/publications/Client%20Alert/2026/RSM%20Indonesia%20Client%20Alert%20-%20PP%20332026%20Six%20Implementation%20Priorities%20before%2016%20January%202027.pdf)). Any launch will fall under it. Build for consent records, access, correction and deletion requests, retention, and a 72-hour breach notice. If servers sit outside Indonesia, check the cross-border transfer rules. Have counsel confirm all of this.

## 8. Security plan

| Threat | Control | Proof required |
|---|---|---|
| Price or total tampering | Server computes every amount | Unit and API tests |
| Overselling | Single conditional update, locks in fixed order | Concurrency test |
| Forged or replayed webhook | Signature or token, status query, unique event id | Replay and forgery tests |
| Reading another customer's order | Ownership check per resource, hashed guest token | IDOR tests |
| Account takeover | Argon2id, throttling, TOTP, session rotation | Auth tests |
| CSRF, XSS, clickjacking | CSRF token, sanitised rich text, CSP, frame denial | Browser tests |
| Malicious upload | Content sniffing, size limits, re-encoding, no raw SVG | Upload tests |
| Coupon guessing | Rate limits, generic errors | Rate-limit tests |
| Secret or PII leakage | Redacting logger, secret scanning in CI | Log tests, scan |
| Staff abuse | Deny-by-default RBAC, re-authentication for refunds and secrets, append-only audit | Permission matrix tests |

## 9. Phases

The roadmap's milestones 0 to 6 are used; they cover the brief's phases 0 to 4.

| Phase | Delivers and main files | Exit check |
|---|---|---|
| **M0 Discovery** (now) | This plan, `backend/app/core`, `backend/app/modules/*` domain rules, `backend/migrations/sql`, `backend/seeds`, `backend/scripts`, `preview/` | Tests pass; preview reviewed by you |
| **M1 Foundation** | `backend/app/main.py`, config, SQLAlchemy models, Alembic, sessions, RBAC, MFA, audit, health, logging, `frontend/` shell, CI, `.env.example` | Secure admin login deployed to staging |
| **M2 Catalog and storefront** | `modules/catalog`, `localization`, `cms`, media upload; `frontend/app/[locale]/(storefront)`; catalog admin | Staff add a product and a shopper finds it |
| **M3 Commerce core** | `cart`, `checkout`, `inventory`, `orders`, `payments`, `shipping`, worker, emails | Sandbox order proven, including failure, expiry, refund, duplicates |
| **M4 Operations** | Orders, returns, vouchers, shipping zones, theme, CMS, staff, CSV | A non-developer runs the store |
| **M5 Experience and growth** | 3D viewer, pixels and consent, UTM, landing pages, SEO, performance, accessibility | Measured Web Vitals and event flow |
| **M6 Hardening** | Security review, load test, restore drill, monitoring, runbooks, live activation | All release gates in 09 pass |

**Suggested first launch:** M1 to M3, the order and voucher parts of M4, and the legal and security gates of M6. 3D, landing-page builder, CSV and ad integrations follow.

Every phase ends with tests run, screenshots at 360, 768 and 1280 px, `CHANGELOG.md` updated, and a list of what is unfinished.

## 10. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| No package access or hosting | The real stack cannot start | Allow downloads and provide a staging server |
| Provider approval takes time | Launch waits | Apply during M1, build against sandbox |
| No product photography | Weak storefront | Plan a shoot with M2 |
| Scope is large for one release | Late, thinly tested | Use the suggested first launch |
| Single server | Outage takes the store down | Backups offsite, tested restore, managed database |
| Payment edge cases | Lost or duplicated money | Findings 7 to 10, daily reconciliation |

## 11. What I need to start M1

1. A session with package downloads allowed (a network setting on your account; a new chat picks up the change).
2. A staging server or hosting account you own (I cannot host the application).
3. Answers to the bold rows in section 4, when you have them. M1 can start without them.
