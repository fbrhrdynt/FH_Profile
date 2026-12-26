# Security

**State on 2026-12-26: there is no running service, so there is nothing to
attack yet and nothing here is production-ready.** The repository holds security
building blocks and database guards. Most of them protect nothing until an API
calls them. No independent security review has been done.

## In place, with tests

| Area | What it does | Code |
|---|---|---|
| Passwords | Argon2id (64 MiB, 3 passes, 4 lanes); 10 to 128 characters; rejects a short list of common passwords; a decoy hash for unknown accounts | `app/core/passwords.py` |
| Tokens | 256-bit random; only a SHA-256 hash is stored; CSRF token is an HMAC bound to the session | `app/core/tokens.py` |
| Second factor | TOTP with replay protection; ten recovery codes, stored hashed | `app/core/totp.py` |
| Provider credentials | AES-256-GCM with a key id and a context binding, so a value cannot be moved to another row; the key stays outside the database | `app/core/secretbox.py` |
| Logs | Secrets and personal data are masked | `app/core/redaction.py` |
| Permissions | Deny by default; a second factor for every staff role; owner-only actions; recent re-authentication for refunds, payment settings, users, roles and exports | `app/modules/identity/permissions.py` |
| Payments | A notification's status is never trusted: the status must be confirmed with the provider, and reference, currency and amount must match | `app/modules/payments/processing.py` |
| Database | Stock cannot be oversold; order totals must add up; voucher limits hold under concurrency; a webhook event is claimed once; refunds cannot exceed the payment; audit, stock movement, order history and consent records are append-only | `migrations/sql/0001_initial.up.sql` |
| Rate limiting | Redis token bucket | `app/core/ratelimit.lua` |

## Not in place

All of these are needed before any real customer or real money:

- HTTP API, login, session cookies (`Secure`, `HttpOnly`, `SameSite`), CSRF
  checks on requests, and permission checks on every endpoint and record (IDOR).
- Rate limits on login, search, voucher, checkout, password reset and webhooks.
- A breached-password check (the common list is very short).
- HTTPS, security headers and Content Security Policy, CORS allowlist.
- Upload validation, image decoding, SSRF protection, rich text sanitising.
- A separate least-privilege database account for the application. The
  append-only rules are triggers, which the table owner can disable.
- Payment webhooks verified against the Midtrans or Xendit sandbox, and
  reconciliation with the provider.
- Consent banner, data export and deletion, retention schedule.
- Dependency, secret and static scanning in CI; monitoring and alerts;
  encrypted off-site backups; an incident owner.

## The preview

The preview is a prototype. It has no authentication: its roles only show how
the screens would look for each one, and anyone who opens it can use the admin.
Its data lives in the viewer's browser. Never enter real customer data,
passwords, card numbers or keys into it.

## Secrets

No credentials belong in this repository. `.env.example` lists names only. Test
credentials are passed in through environment variables.

## Reporting a problem

The owner has not yet named a security contact. Add one before launch.
