"""Migration round trip and the rules the database itself enforces."""

from conftest import Database, migration

OWN_OBJECTS = """
SELECT (SELECT count(*) FROM pg_tables WHERE schemaname = 'public')
     + (SELECT count(*) FROM pg_proc p
         WHERE p.pronamespace = 'public'::regnamespace
           AND NOT EXISTS (SELECT 1 FROM pg_depend d
                            WHERE d.objid = p.oid AND d.deptype = 'e'));
"""


def test_migration_up_down_up(empty_db: Database):
    up, down = migration("0001_initial.up.sql"), migration("0001_initial.down.sql")
    empty_db.run(up)
    assert int(empty_db.value(OWN_OBJECTS)) > 80
    empty_db.run(down)
    assert empty_db.value(OWN_OBJECTS) == "0"
    empty_db.run(up)


def test_stock_can_never_be_oversold_even_by_hand(db: Database):
    db.fails("UPDATE inventory_levels SET reserved = 11 WHERE variant_id = 1;", "no_overselling")
    db.fails("UPDATE inventory_levels SET on_hand = -1 WHERE variant_id = 1;", "violates check")


def test_order_totals_must_add_up(db: Database):
    db.run("SELECT test_order('A', ARRAY[1]);")
    db.fails("UPDATE orders SET total_minor = 1;", "totals_add_up")
    db.fails("UPDATE order_items SET line_total_minor = 1;", "violates check")


def test_scheduled_prices_cannot_overlap(db: Database):
    insert = ("INSERT INTO product_prices (variant_id, currency, kind, amount_minor, starts_at,"
              " ends_at) VALUES (1, 'IDR', 'scheduled', 900, '{}', '{}');")
    db.run(insert.format("2027-01-01", "2027-01-10"))
    db.fails(insert.format("2027-01-05", "2027-01-20"), "no_overlapping_schedules")
    db.run(insert.format("2027-01-10", "2027-01-20"))  # back to back is fine
    base = "INSERT INTO product_prices (variant_id, currency, kind, amount_minor) "
    db.run(base + "VALUES (1, 'IDR', 'base', 1000);")
    db.fails(base + "VALUES (1, 'IDR', 'base', 2000);", "one_base_price")


def test_logs_are_append_only(db: Database):
    db.run("INSERT INTO audit_logs (actor_label, action, resource_type) "
           "VALUES ('owner', 'settings.update', 'theme');")
    for sql in ("UPDATE audit_logs SET action = 'x';", "DELETE FROM audit_logs;",
                "TRUNCATE audit_logs;"):
        db.fails(sql, "append-only")
    # the other logs cannot be emptied in one statement either
    for table in ("inventory_movements", "order_status_history", "consent_records"):
        db.fails(f"TRUNCATE {table};", "append-only")


def test_plaintext_passwords_cannot_be_stored(db: Database):
    db.fails("INSERT INTO users (email_normalized, password_hash) VALUES ('a@b.co', 'hunter2');",
             "violates check")


def test_publishing_and_3d_rules(db: Database):
    db.fails("INSERT INTO products (slug, status) VALUES ('tas', 'published');", "violates check")
    db.fails("INSERT INTO product_media (product_id, media_type, object_key) "
             "VALUES (1, 'model', 'm.glb');", "violates check")


def test_indonesian_search_and_autocomplete(db: Database):
    db.run("INSERT INTO product_translations (product_id, locale, name, material) "
           "VALUES (1, 'id', 'Kemeja Linen Lengan Panjang', 'linen');")
    hit = db.value("SELECT count(*) FROM product_translations "
                   "WHERE search @@ websearch_to_tsquery('indonesian', 'kemeja panjang');")
    typo = db.value("SELECT count(*) FROM product_translations "
                    "WHERE 'kemej lin' <% name;")
    assert (hit, typo) == ("1", "1")
