-- Reference data every installation needs: languages, roles and permissions.
-- Mirrors app/modules/identity/permissions.py (tests/db/test_seeds.py checks this).
-- Load once, after migrations. Creates no user accounts and no passwords.

BEGIN;

INSERT INTO locales (locale, enabled, is_default) VALUES ('id', true, true), ('en', true, false)
ON CONFLICT (locale) DO NOTHING;

INSERT INTO permissions (code) VALUES
  ('catalog:read'),
  ('catalog:write'),
  ('inventory:read'),
  ('inventory:adjust'),
  ('orders:read'),
  ('orders:note'),
  ('orders:fulfil'),
  ('orders:cancel'),
  ('orders:refund'),
  ('returns:review'),
  ('customers:read'),
  ('customers:read_pii'),
  ('promotions:write'),
  ('content:write'),
  ('theme:publish'),
  ('marketing:configure'),
  ('shipping:write'),
  ('settings:write'),
  ('payments:configure'),
  ('store:maintenance'),
  ('users:manage'),
  ('roles:manage'),
  ('audit:read'),
  ('reports:read'),
  ('exports:run')
ON CONFLICT (code) DO NOTHING;

INSERT INTO roles (name) VALUES
  ('owner'),
  ('store_admin'),
  ('catalog_manager'),
  ('marketing_manager'),
  ('fulfillment'),
  ('support'),
  ('analyst')
ON CONFLICT (name) DO NOTHING;

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM (VALUES
  ('owner', 'catalog:read'),
  ('owner', 'catalog:write'),
  ('owner', 'inventory:read'),
  ('owner', 'inventory:adjust'),
  ('owner', 'orders:read'),
  ('owner', 'orders:note'),
  ('owner', 'orders:fulfil'),
  ('owner', 'orders:cancel'),
  ('owner', 'orders:refund'),
  ('owner', 'returns:review'),
  ('owner', 'customers:read'),
  ('owner', 'customers:read_pii'),
  ('owner', 'promotions:write'),
  ('owner', 'content:write'),
  ('owner', 'theme:publish'),
  ('owner', 'marketing:configure'),
  ('owner', 'shipping:write'),
  ('owner', 'settings:write'),
  ('owner', 'payments:configure'),
  ('owner', 'store:maintenance'),
  ('owner', 'users:manage'),
  ('owner', 'roles:manage'),
  ('owner', 'audit:read'),
  ('owner', 'reports:read'),
  ('owner', 'exports:run'),
  ('store_admin', 'catalog:read'),
  ('store_admin', 'catalog:write'),
  ('store_admin', 'inventory:read'),
  ('store_admin', 'inventory:adjust'),
  ('store_admin', 'orders:read'),
  ('store_admin', 'orders:note'),
  ('store_admin', 'orders:fulfil'),
  ('store_admin', 'orders:cancel'),
  ('store_admin', 'orders:refund'),
  ('store_admin', 'returns:review'),
  ('store_admin', 'customers:read'),
  ('store_admin', 'customers:read_pii'),
  ('store_admin', 'promotions:write'),
  ('store_admin', 'content:write'),
  ('store_admin', 'theme:publish'),
  ('store_admin', 'marketing:configure'),
  ('store_admin', 'shipping:write'),
  ('store_admin', 'settings:write'),
  ('store_admin', 'audit:read'),
  ('store_admin', 'reports:read'),
  ('store_admin', 'exports:run'),
  ('catalog_manager', 'catalog:read'),
  ('catalog_manager', 'catalog:write'),
  ('catalog_manager', 'inventory:read'),
  ('catalog_manager', 'inventory:adjust'),
  ('marketing_manager', 'catalog:read'),
  ('marketing_manager', 'promotions:write'),
  ('marketing_manager', 'content:write'),
  ('marketing_manager', 'marketing:configure'),
  ('marketing_manager', 'reports:read'),
  ('fulfillment', 'inventory:read'),
  ('fulfillment', 'orders:read'),
  ('fulfillment', 'orders:note'),
  ('fulfillment', 'orders:fulfil'),
  ('support', 'orders:read'),
  ('support', 'orders:note'),
  ('support', 'returns:review'),
  ('support', 'customers:read'),
  ('analyst', 'reports:read')
) AS m(role, code)
JOIN roles r ON r.name = m.role JOIN permissions p ON p.code = m.code
ON CONFLICT DO NOTHING;

COMMIT;
