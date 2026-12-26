"""The seed files load into a freshly migrated database and agree with the code."""

from pathlib import Path

from app.modules.identity.permissions import ROLE_PERMISSIONS
from conftest import Database, migration

SEEDS = Path(__file__).parents[2] / "seeds"


def load(database: Database, *names: str) -> None:
    for name in names:
        database.run((SEEDS / name).read_text())


def test_reference_roles_match_the_code_and_reload_is_harmless(empty_db: Database):
    empty_db.run(migration("0001_initial.up.sql"))
    load(empty_db, "reference.sql", "reference.sql")
    stored = set(
        empty_db.value(
            "SELECT r.name || ' ' || p.code FROM role_permissions rp"
            " JOIN roles r ON r.id = rp.role_id JOIN permissions p ON p.id = rp.permission_id;"
        ).splitlines()
    )
    assert stored == {f"{role} {p.value}" for role, perms in ROLE_PERMISSIONS.items() for p in perms}
    assert empty_db.value("SELECT count(*) FROM users;") == "0"


def test_demo_shop_is_complete_and_usable(empty_db: Database):
    empty_db.run(migration("0001_initial.up.sql"))
    load(empty_db, "reference.sql", "demo.sql")
    one = empty_db.value
    assert one("SELECT count(*) FROM products WHERE status = 'published';") == "12"
    assert one("SELECT count(*) FROM product_variants;") == "78"
    # every variant can be priced and counted
    assert (
        one(
            "SELECT count(*) FROM product_variants v WHERE NOT EXISTS (SELECT 1 FROM product_prices p"
            " WHERE p.variant_id = v.id AND p.kind = 'base');"
        )
        == "0"
    )
    assert (
        one(
            "SELECT count(*) FROM product_variants v LEFT JOIN inventory_levels l"
            " ON l.variant_id = v.id WHERE l.variant_id IS NULL;"
        )
        == "0"
    )
    # the movement log explains every unit on hand
    assert (
        one(
            "SELECT count(*) FROM inventory_levels l WHERE l.on_hand <> (SELECT coalesce(sum(delta), 0)"
            " FROM inventory_movements m WHERE m.variant_id = l.variant_id);"
        )
        == "0"
    )
    # every product has both languages, one primary category, and Indonesian search works
    assert one("SELECT count(*) FROM product_translations;") == "24"
    assert one("SELECT count(*) FROM product_categories WHERE is_primary;") == "12"
    assert (
        int(
            one(
                "SELECT count(*) FROM product_translations WHERE locale = 'id'"
                " AND search @@ websearch_to_tsquery('indonesian', 'kemeja linen');"
            )
        )
        >= 2
    )
    # ids set by hand did not leave the sequences behind
    empty_db.run("INSERT INTO products (slug) VALUES ('baru');")


def test_demo_data_is_refused_on_a_database_with_a_shop(empty_db: Database):
    empty_db.run(migration("0001_initial.up.sql"))
    load(empty_db, "reference.sql", "demo.sql")
    empty_db.fails((SEEDS / "demo.sql").read_text(), "demo seed refused")
    assert empty_db.value("SELECT count(*) FROM products;") == "12"
