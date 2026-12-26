# Operations

There is no deployed service yet. This file covers what can be operated today,
the database, and lists what has to be written before launch.

## Database

Apply, in order, on an empty database:

    psql -v ON_ERROR_STOP=1 -d "$DATABASE" -f backend/migrations/sql/0001_initial.up.sql
    psql -v ON_ERROR_STOP=1 -d "$DATABASE" -f backend/seeds/reference.sql

`0001_initial.down.sql` removes everything the migration created, **including all
data**. Use it only on a database you are prepared to lose. Alembic takes over
running these files in milestone M1.

The migration creates the `pg_trgm` and `btree_gist` extensions, so the role
needs the right to create them (on PostgreSQL 16, owning the database is enough).

## Scheduled work the API will need

`SELECT expire_reservations();` releases stock and vouchers held by unpaid
orders whose time has run out. Once the API exists it has to run about every
minute. It is safe to run twice at once. Nothing runs it today.

## Backup and restore

Back up with `pg_dump --format=custom`. To prove a backup can be restored:

    backend/scripts/restore_drill.sh SOURCE_DATABASE_URL ADMIN_DATABASE_URL

It dumps the source, restores into a new throwaway database, compares every
table's row count and the whole schema, and drops the throwaway. Run it on a
server that is not production, with nothing writing to the source.

Last drill: 2026-12-26, on the demo data, PostgreSQL 16: 72 tables, 817 rows,
schema identical. This shows the procedure works. It says nothing about a
production backup, which does not exist.

Still to decide: how often to back up, how long to keep copies, where the
off-site copy lives, encryption, and how much data loss and downtime are
acceptable.

## To write before launch

- Deployment, health checks and rollback for the API, worker and web apps.
- Monitoring and alerts: failed logins, permission changes, webhook failures,
  orders in `needs_review`, unusual refunds.
- Incident runbook with named people.
- Payment reconciliation and the `needs_review` procedure.
- Key rotation for provider credentials (the encryption already carries a key id).
- Load test results.
