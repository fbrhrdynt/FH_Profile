"""PostgreSQL tests. They drive a real server through ``psql`` (no driver needed).

Set TEST_DATABASE_URL to a role that may create databases, for example
``postgresql://shop_test:password@127.0.0.1:5432/postgres``. Without it these
tests are skipped. Every test gets its own database, cloned from a migrated
template, and drops it afterwards.
"""

from __future__ import annotations

import os
import subprocess
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import pytest

ADMIN_URL = os.environ.get("TEST_DATABASE_URL", "")
MIGRATIONS = Path(__file__).parents[2] / "migrations" / "sql"
PSQL = ["psql", "-X", "-q", "-At", "-v", "ON_ERROR_STOP=1"]

# Small fixtures: two variants of one product, 10 units each.
SEED = """
INSERT INTO locales VALUES ('id', true, true), ('en', true, false);
INSERT INTO inventory_locations (code, name) VALUES ('main', 'Main');
INSERT INTO products (slug, status, published_at) VALUES ('kemeja-linen', 'published', now());
INSERT INTO product_variants (product_id, sku) VALUES (1, 'KL-M'), (1, 'KL-L');
INSERT INTO inventory_levels (variant_id, location_id, on_hand) VALUES (1, 1, 10), (2, 1, 10);

CREATE FUNCTION test_order(p_number text, p_items integer[], p_qty integer DEFAULT 1)
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE new_id bigint; v integer;
BEGIN
  INSERT INTO orders (public_number, access_token_hash, email, currency, subtotal_minor,
                      tax_inclusive, total_minor, shipping_address, shipping_method_code, locale)
  VALUES (p_number, 'hash', 'a@b.co', 'IDR', 1000, true, 1000, '{}', 'regular', 'id')
  RETURNING id INTO new_id;
  FOREACH v IN ARRAY p_items LOOP
    INSERT INTO order_items (order_id, variant_id, product_name, variant_label, sku,
                             unit_price_minor, quantity, line_total_minor)
    VALUES (new_id, v, 'Kemeja', 'M', 'KL', 1000, p_qty, 1000 * p_qty);
  END LOOP;
  RETURN new_id;
END $$;
"""


def _with_database(url: str, name: str) -> str:
    parts = urlsplit(url)
    return urlunsplit(parts._replace(path=f"/{name}"))


class Database:
    def __init__(self, url: str) -> None:
        self.url = url

    def run(self, sql: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        done = subprocess.run(
            [*PSQL, self.url, "-f", "-"], input=sql, capture_output=True, text=True, timeout=60
        )
        if check and done.returncode != 0:
            raise AssertionError(done.stderr)
        return done

    def value(self, sql: str) -> str:
        return self.run(sql).stdout.strip()

    def fails(self, sql: str, message: str) -> None:
        done = self.run(sql, check=False)
        assert done.returncode != 0, f"expected failure containing {message!r}"
        assert message in done.stderr, done.stderr

    def race(self, scripts: list[str]) -> list[subprocess.CompletedProcess[str]]:
        """Open one session per script, hold them all at a barrier, release together."""
        pipes = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     text=True)
        gate = subprocess.Popen([*PSQL, self.url], **pipes)
        assert gate.stdin and gate.stdout
        gate.stdin.write("SELECT pg_advisory_lock(777);\n\\echo locked\n")
        gate.stdin.flush()
        while gate.stdout.readline().strip() != "locked":
            pass
        workers = []
        for script in scripts:
            worker = subprocess.Popen([*PSQL, self.url], **pipes)
            assert worker.stdin
            worker.stdin.write(f"SELECT pg_advisory_lock_shared(777);\n{script}\n")
            worker.stdin.close()
            worker.stdin = None
            workers.append(worker)
        deadline = time.monotonic() + 30
        waiting = "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted"
        while int(self.value(waiting)) < len(scripts):
            assert time.monotonic() < deadline, "workers did not reach the barrier"
            time.sleep(0.02)
        gate.communicate("SELECT pg_advisory_unlock(777);\n", timeout=30)
        results = []
        for worker in workers:
            out, err = worker.communicate(timeout=60)
            results.append(subprocess.CompletedProcess(worker.args, worker.returncode, out, err))
        return results


def drop_database(admin: Database, name: str) -> None:
    """Plain DROP, retried. ``WITH (FORCE)`` needs rights this test role does not have
    when autovacuum happens to be connected; a plain DROP stops autovacuum itself."""
    for _ in range(20):
        if admin.run(f"DROP DATABASE IF EXISTS {name}", check=False).returncode == 0:
            return
        time.sleep(0.25)
    admin.run(f"DROP DATABASE IF EXISTS {name}")


def migration(name: str) -> str:
    return (MIGRATIONS / name).read_text()


@pytest.fixture(scope="session")
def admin() -> Database:
    if not ADMIN_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    return Database(ADMIN_URL)


@pytest.fixture(scope="session")
def template(admin: Database) -> Iterator[str]:
    name = f"tmpl_{uuid.uuid4().hex[:10]}"
    admin.run(f"CREATE DATABASE {name}")
    database = Database(_with_database(ADMIN_URL, name))
    database.run(migration("0001_initial.up.sql"))
    database.run(SEED)
    yield name
    drop_database(admin, name)


@pytest.fixture
def db(admin: Database, template: str) -> Iterator[Database]:
    name = f"t_{uuid.uuid4().hex[:10]}"
    admin.run(f"CREATE DATABASE {name} TEMPLATE {template}")
    yield Database(_with_database(ADMIN_URL, name))
    drop_database(admin, name)


@pytest.fixture
def empty_db(admin: Database) -> Iterator[Database]:
    name = f"e_{uuid.uuid4().hex[:10]}"
    admin.run(f"CREATE DATABASE {name}")
    yield Database(_with_database(ADMIN_URL, name))
    drop_database(admin, name)
