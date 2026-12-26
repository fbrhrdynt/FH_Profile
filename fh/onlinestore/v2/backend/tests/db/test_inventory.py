"""Stock reservation lifecycle."""

from conftest import Database

STOCK = "SELECT on_hand || '/' || reserved FROM inventory_levels WHERE variant_id = {};"


def test_reservation_is_all_or_nothing(db: Database):
    db.run("UPDATE inventory_levels SET on_hand = 0 WHERE variant_id = 2;")
    db.fails("BEGIN; SELECT reserve_stock(test_order('A', ARRAY[1, 2]), 1, '15 min'); COMMIT;",
             "insufficient_stock")
    assert db.value(STOCK.format(1)) == "10/0"


def test_safety_stock_is_not_sold(db: Database):
    db.run("UPDATE inventory_levels SET safety_stock = 8 WHERE variant_id = 1;")
    db.fails("SELECT reserve_stock(test_order('A', ARRAY[1], 3), 1, '15 min');",
             "insufficient_stock")
    db.run("SELECT reserve_stock(test_order('B', ARRAY[1], 2), 1, '15 min');")


def test_an_order_cannot_be_reserved_twice(db: Database):
    order = db.value("SELECT test_order('A', ARRAY[1], 2);")
    db.run(f"SELECT reserve_stock({order}, 1, '15 min');")
    db.fails(f"SELECT reserve_stock({order}, 1, '15 min');", "already_reserved")
    assert db.value(STOCK.format(1)) == "10/2"


def test_commit_is_idempotent_and_recorded(db: Database):
    order = db.value("SELECT test_order('A', ARRAY[1], 2);")
    db.run(f"SELECT reserve_stock({order}, 1, '15 min');")
    assert db.value(f"SELECT commit_reservation({order});") == "1"
    assert db.value(f"SELECT commit_reservation({order});") == "0"
    assert db.value(STOCK.format(1)) == "8/0"
    assert db.value("SELECT delta || ':' || reason FROM inventory_movements;") == "-2:sale"


def test_release_returns_the_stock_once(db: Database):
    order = db.value("SELECT test_order('A', ARRAY[1], 2);")
    db.run(f"SELECT reserve_stock({order}, 1, '15 min');")
    assert db.value(f"SELECT release_reservation({order});") == "1"
    assert db.value(f"SELECT release_reservation({order});") == "0"
    assert db.value(STOCK.format(1)) == "10/0"


def test_expiry_closes_the_order_and_frees_stock_and_coupon(db: Database):
    order = db.value("SELECT test_order('A', ARRAY[1], 2);")
    db.run("INSERT INTO coupons (code_normalized, kind, value, currency, usage_limit_total) "
           "VALUES ('HEMAT', 'fixed', 100, 'IDR', 1);")
    db.run(f"SELECT reserve_stock({order}, 1, '-1 second'); "
           f"SELECT hold_coupon(1, {order}, 'a@b.co', 100);")
    assert db.value("SELECT expire_reservations();") == order
    assert db.value("SELECT expire_reservations();") == ""
    assert db.value("SELECT status FROM orders;") == "expired"
    assert db.value(STOCK.format(1)) == "10/0"
    assert db.value("SELECT held_count || '/' || used_count FROM coupons;") == "0/0"


def test_late_payment_is_refused_stock_that_was_sold_on(db: Database):
    late = db.value("SELECT test_order('A', ARRAY[1], 6);")
    db.run(f"SELECT reserve_stock({late}, 1, '-1 second'); SELECT expire_reservations();")
    other = db.value("SELECT test_order('B', ARRAY[1], 10);")
    db.run(f"SELECT reserve_stock({other}, 1, '15 min'); SELECT commit_reservation({other});")
    # The service catches this and moves the order to needs_review.
    db.fails(f"SELECT reserve_stock({late}, 1, '5 min');", "insufficient_stock")
    assert db.value(STOCK.format(1)) == "0/0"


def test_late_payment_consumes_a_released_coupon(db: Database):
    order = db.value("SELECT test_order('A', ARRAY[1]);")
    db.run("INSERT INTO coupons (code_normalized, kind, value, currency) "
           "VALUES ('HEMAT', 'fixed', 100, 'IDR');")
    db.run(f"SELECT hold_coupon(1, {order}, 'a@b.co', 100); SELECT release_coupon({order});")
    db.run(f"SELECT consume_coupon({order}); SELECT consume_coupon({order});")
    assert db.value("SELECT held_count || '/' || used_count FROM coupons;") == "0/1"
