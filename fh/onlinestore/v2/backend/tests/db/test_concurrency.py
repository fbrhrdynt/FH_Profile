"""Races. Sessions are held at a barrier and released at the same instant."""

from conftest import Database


def succeeded(results):
    return [r for r in results if r.returncode == 0]


def slow_down(db: Database, table: str, event: str, seconds: float = 0.05) -> None:
    """Pause after each write, so racing sessions are certain to overlap."""
    db.run(f"""
    CREATE OR REPLACE FUNCTION test_pause() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN PERFORM pg_sleep(TG_ARGV[0]::float); RETURN NULL; END $$;
    CREATE TRIGGER pause_{table} AFTER {event} ON {table}
      FOR EACH ROW EXECUTE FUNCTION test_pause('{seconds}');
    """)


def test_forty_buyers_ten_units(db: Database):
    db.run("SELECT test_order('O' || n, ARRAY[1]) FROM generate_series(1, 40) n;")
    results = db.race([f"SELECT reserve_stock({n}, 1, '15 min');" for n in range(1, 41)])
    assert len(succeeded(results)) == 10
    assert all("insufficient_stock" in r.stderr for r in results if r.returncode)
    assert db.value("SELECT on_hand || '/' || reserved FROM inventory_levels "
                    "WHERE variant_id = 1;") == "10/10"


def test_control_check_then_act_is_stopped_by_the_constraint(db: Database):
    """Shows the harness really does overlap, and that bad code still cannot oversell."""
    db.run("""
    CREATE FUNCTION naive_reserve() RETURNS void LANGUAGE plpgsql AS $$
    DECLARE free integer;
    BEGIN
      SELECT on_hand - reserved INTO free FROM inventory_levels WHERE variant_id = 1;
      PERFORM pg_sleep(0.5);
      IF free >= 1 THEN
        UPDATE inventory_levels SET reserved = reserved + 1 WHERE variant_id = 1;
      END IF;
    END $$;
    """)
    results = db.race(["SELECT naive_reserve();"] * 30)
    assert len(succeeded(results)) == 10
    assert sum("no_overselling" in r.stderr for r in results) == 20


def mixed_orders(db: Database, count: int) -> None:
    db.run("UPDATE inventory_levels SET on_hand = 100;")
    db.run("SELECT test_order('O' || n, CASE WHEN n % 2 = 0 THEN ARRAY[1, 2] "
           f"ELSE ARRAY[2, 1] END) FROM generate_series(1, {count}) n;")


def test_opposite_item_order_does_not_deadlock(db: Database):
    mixed_orders(db, 16)
    slow_down(db, "inventory_levels", "UPDATE")
    results = db.race([f"SELECT reserve_stock({n}, 1, '15 min');" for n in range(1, 17)])
    assert len(succeeded(results)) == 16, [r.stderr for r in results if r.returncode][:2]


def test_control_unordered_locking_does_deadlock(db: Database):
    """Shows the previous test can catch the bug it guards against."""
    mixed_orders(db, 8)
    slow_down(db, "inventory_levels", "UPDATE")
    db.run("""
    CREATE FUNCTION unordered_reserve(p_order bigint) RETURNS void LANGUAGE plpgsql AS $$
    DECLARE item record;
    BEGIN
      FOR item IN SELECT variant_id FROM order_items WHERE order_id = p_order ORDER BY id LOOP
        UPDATE inventory_levels SET reserved = reserved + 1 WHERE variant_id = item.variant_id;
      END LOOP;
    END $$;
    """)
    results = db.race([f"SELECT unordered_reserve({n});" for n in range(1, 9)])
    assert any("deadlock detected" in r.stderr for r in results)


def make_coupon(db: Database, total: str, per_customer: str, orders: int) -> None:
    db.run("INSERT INTO coupons (code_normalized, kind, value, currency, usage_limit_total,"
           f" usage_limit_per_customer) VALUES ('LIMIT', 'fixed', 100, 'IDR', {total},"
           f" {per_customer});")
    db.run(f"SELECT test_order('O' || n, ARRAY[1]) FROM generate_series(1, {orders}) n;")


def test_coupon_total_limit_holds_under_load(db: Database):
    make_coupon(db, "5", "NULL", 30)
    results = db.race([f"SELECT hold_coupon(1, {n}, 'u{n}@b.co', 100);" for n in range(1, 31)])
    assert len(succeeded(results)) == 5
    assert db.value("SELECT held_count FROM coupons;") == "5"


def test_coupon_per_customer_limit_holds_under_load(db: Database):
    make_coupon(db, "NULL", "1", 10)
    results = db.race([f"SELECT hold_coupon(1, {n}, 'same@b.co', 100);" for n in range(1, 11)])
    assert len(succeeded(results)) == 1
    assert db.value("SELECT held_count FROM coupons;") == "1"


def test_duplicate_webhooks_are_claimed_once(db: Database):
    claim = "SELECT claim_payment_event('sandbox', 'evt-1', 'paid', '{}');"
    results = db.race([claim] * 25)
    assert len(succeeded(results)) == 25
    assert sum(r.stdout.split().count("t") for r in results) == 1


def paid_payment(db: Database) -> None:
    db.run("SELECT test_order('A', ARRAY[1]);")
    db.run("INSERT INTO payments (order_id, provider, reference, method, status, amount_minor,"
           " currency, idempotency_key) VALUES (1, 'sandbox', 'pay_1', 'qris', 'paid', 1000,"
           " 'IDR', 'create-1');")


def test_concurrent_refunds_never_exceed_the_payment(db: Database):
    paid_payment(db)
    slow_down(db, "refunds", "INSERT", 0.1)
    results = db.race([f"SELECT request_refund(1, 1000, 'damaged', 'refund-{n}');"
                       for n in range(10)])
    assert len(succeeded(results)) == 1
    assert db.value("SELECT sum(amount_minor) FROM refunds;") == "1000"


def test_a_repeated_refund_click_creates_one_refund(db: Database):
    paid_payment(db)
    results = db.race(["SELECT request_refund(1, 400, 'damaged', 'click-1');"] * 10)
    assert len(succeeded(results)) == 10
    assert db.value("SELECT count(*) FROM refunds;") == "1"
    db.fails("SELECT request_refund(1, 500, 'damaged', 'click-1');", "idempotency_conflict")


def test_payment_racing_expiry_ends_in_one_consistent_state(db: Database):
    db.run("UPDATE inventory_levels SET on_hand = 100;")
    db.run("SELECT test_order('O' || n, ARRAY[1], 2) FROM generate_series(1, 20) n;")
    db.run("SELECT reserve_stock(n, 1, '-1 second') FROM generate_series(1, 20) n;")
    slow_down(db, "inventory_levels", "UPDATE", 0.02)
    # What the payment service does: lock the order, then act on its state.
    pay = """
    DO $$ DECLARE state text; BEGIN
      SELECT status INTO state FROM orders WHERE id = {0} FOR UPDATE;
      IF state = 'expired' THEN PERFORM reserve_stock({0}, 1, '5 min'); END IF;
      PERFORM commit_reservation({0});
      UPDATE orders SET status = 'paid' WHERE id = {0};
    END $$;
    """
    scripts = [pay.format(n) for n in range(1, 21)] + ["SELECT expire_reservations();"] * 4
    results = db.race(scripts)
    assert len(succeeded(results)) == 24, [r.stderr for r in results if r.returncode][:2]
    assert db.value("SELECT count(*) FROM orders WHERE status = 'paid';") == "20"
    assert db.value("SELECT on_hand || '/' || reserved FROM inventory_levels "
                    "WHERE variant_id = 1;") == "60/0"
    assert db.value("SELECT count(*) FROM stock_reservations WHERE status = 'committed';") == "20"
