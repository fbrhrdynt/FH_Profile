-- 0001_initial: the model in 03_DATA_MODEL.md plus the gaps listed in
-- IMPLEMENTATION_PLAN.md section 3.1. Alembic applies this file from M1.
-- Money: bigint minor units with an ISO 4217 code. Timestamps: timestamptz (UTC).

CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE FUNCTION set_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at := now();
  RETURN NEW;
END $$;

CREATE FUNCTION forbid_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
END $$;

-- Store and localisation ------------------------------------------------------

CREATE TABLE locales (
  locale      text PRIMARY KEY CHECK (locale ~ '^[a-z]{2}$'),
  enabled     boolean NOT NULL DEFAULT true,
  is_default  boolean NOT NULL DEFAULT false
);
CREATE UNIQUE INDEX one_default_locale ON locales (is_default) WHERE is_default;

CREATE TABLE stores (  -- single store: multi-vendor is a non-goal
  id                smallint PRIMARY KEY DEFAULT 1 CHECK (id = 1),
  name              text NOT NULL,
  legal_name        text,
  default_locale    text NOT NULL REFERENCES locales,
  default_currency  char(3) NOT NULL CHECK (default_currency ~ '^[A-Z]{3}$'),
  timezone          text NOT NULL DEFAULT 'Asia/Jakarta',
  status            text NOT NULL DEFAULT 'live' CHECK (status IN ('live', 'maintenance'))
);

-- Identity and access ---------------------------------------------------------

CREATE TABLE users (
  id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  public_id           uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
  email_normalized    text NOT NULL UNIQUE
                      CHECK (email_normalized = lower(btrim(email_normalized))
                             AND length(email_normalized) BETWEEN 3 AND 254),
  password_hash       text NOT NULL CHECK (password_hash LIKE '$argon2id$%'),
  status              text NOT NULL DEFAULT 'active'
                      CHECK (status IN ('active', 'disabled', 'deleted')),
  is_staff            boolean NOT NULL DEFAULT false,
  email_verified_at   timestamptz,
  last_login_at       timestamptz,
  failed_login_count  integer NOT NULL DEFAULT 0 CHECK (failed_login_count >= 0),
  locked_until        timestamptz,
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE roles (
  id    smallint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name  text NOT NULL UNIQUE
);
CREATE TABLE permissions (
  id    smallint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  code  text NOT NULL UNIQUE
);
CREATE TABLE role_permissions (
  role_id        smallint NOT NULL REFERENCES roles ON DELETE CASCADE,
  permission_id  smallint NOT NULL REFERENCES permissions ON DELETE CASCADE,
  PRIMARY KEY (role_id, permission_id)
);
CREATE TABLE user_roles (
  user_id  bigint NOT NULL REFERENCES users ON DELETE CASCADE,
  role_id  smallint NOT NULL REFERENCES roles ON DELETE CASCADE,
  PRIMARY KEY (user_id, role_id)
);

CREATE TABLE sessions (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id             bigint NOT NULL REFERENCES users ON DELETE CASCADE,
  token_hash          text NOT NULL UNIQUE,
  created_at          timestamptz NOT NULL DEFAULT now(),
  expires_at          timestamptz NOT NULL,
  last_seen_at        timestamptz NOT NULL DEFAULT now(),
  revoked_at          timestamptz,
  mfa_passed_at       timestamptz,
  reauthenticated_at  timestamptz,
  user_agent          text,
  ip                  inet
);
CREATE INDEX sessions_live ON sessions (user_id) WHERE revoked_at IS NULL;

CREATE TABLE auth_tokens (
  token_hash  text PRIMARY KEY,
  user_id     bigint NOT NULL REFERENCES users ON DELETE CASCADE,
  purpose     text NOT NULL CHECK (purpose IN ('password_reset', 'email_verify')),
  expires_at  timestamptz NOT NULL,
  used_at     timestamptz,
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE mfa_methods (
  user_id            bigint NOT NULL REFERENCES users ON DELETE CASCADE,
  kind               text NOT NULL CHECK (kind IN ('totp')),
  secret_ciphertext  bytea NOT NULL,
  confirmed_at       timestamptz,
  last_used_step     bigint,
  PRIMARY KEY (user_id, kind)
);
CREATE TABLE mfa_recovery_codes (
  user_id    bigint NOT NULL REFERENCES users ON DELETE CASCADE,
  code_hash  text NOT NULL,
  used_at    timestamptz,
  PRIMARY KEY (user_id, code_hash)
);

CREATE TABLE audit_logs (
  id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  actor_user_id  bigint REFERENCES users,  -- users are soft-deleted
  actor_label    text NOT NULL,
  action         text NOT NULL,
  resource_type  text NOT NULL,
  resource_id    text,
  before_data    jsonb,  -- redacted by the application
  after_data     jsonb,
  ip             inet,
  user_agent     text,
  request_id     text,
  created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX audit_by_resource ON audit_logs (resource_type, resource_id, created_at DESC);

CREATE TABLE store_settings (
  namespace   text NOT NULL,
  key         text NOT NULL,
  value       jsonb NOT NULL,
  version     integer NOT NULL DEFAULT 1,
  updated_by  bigint REFERENCES users,
  updated_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (namespace, key)
);

CREATE TABLE themes (
  id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  version            integer NOT NULL UNIQUE,
  status             text NOT NULL CHECK (status IN ('draft', 'published', 'archived')),
  tokens             jsonb NOT NULL,
  typography_preset  text NOT NULL,
  created_by         bigint REFERENCES users,
  created_at         timestamptz NOT NULL DEFAULT now(),
  published_at       timestamptz
);
CREATE UNIQUE INDEX one_published_theme ON themes (status) WHERE status = 'published';

-- Catalog ---------------------------------------------------------------------

CREATE TABLE categories (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  parent_id   bigint REFERENCES categories ON DELETE RESTRICT,
  slug        text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
  sort_order  integer NOT NULL DEFAULT 0,
  status      text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'hidden')),
  CHECK (parent_id IS DISTINCT FROM id)
);
CREATE TABLE category_translations (
  category_id      bigint NOT NULL REFERENCES categories ON DELETE CASCADE,
  locale           text NOT NULL REFERENCES locales,
  name             text NOT NULL,
  description      text,
  seo_title        text,
  seo_description  text,
  PRIMARY KEY (category_id, locale)
);

CREATE TABLE size_guides (
  id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name  text NOT NULL,
  body  jsonb NOT NULL
);

CREATE TABLE products (
  id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  public_id      uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
  slug           text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
  status         text NOT NULL DEFAULT 'draft'
                 CHECK (status IN ('draft', 'published', 'archived')),
  brand          text,
  product_type   text,
  tax_category   text NOT NULL DEFAULT 'standard',
  size_guide_id  bigint REFERENCES size_guides,
  published_at   timestamptz,
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now(),
  CHECK (status <> 'published' OR published_at IS NOT NULL)
);
CREATE INDEX products_published ON products (published_at DESC) WHERE status = 'published';

CREATE TABLE product_translations (
  product_id         bigint NOT NULL REFERENCES products ON DELETE CASCADE,
  locale             text NOT NULL REFERENCES locales,
  name               text NOT NULL,
  short_description  text,
  description        text,
  material           text,
  care               text,
  seo_title          text,
  seo_description    text,
  search             tsvector GENERATED ALWAYS AS (
    CASE locale
      WHEN 'id' THEN to_tsvector('indonesian'::regconfig,
        name || ' ' || coalesce(short_description, '') || ' ' || coalesce(material, ''))
      ELSE to_tsvector('english'::regconfig,
        name || ' ' || coalesce(short_description, '') || ' ' || coalesce(material, ''))
    END
  ) STORED,
  PRIMARY KEY (product_id, locale)
);
CREATE INDEX product_search ON product_translations USING gin (search);
CREATE INDEX product_name_trigram ON product_translations USING gin (name gin_trgm_ops);

CREATE TABLE product_categories (
  product_id   bigint NOT NULL REFERENCES products ON DELETE CASCADE,
  category_id  bigint NOT NULL REFERENCES categories ON DELETE RESTRICT,
  is_primary   boolean NOT NULL DEFAULT false,
  PRIMARY KEY (product_id, category_id)
);
CREATE UNIQUE INDEX one_primary_category ON product_categories (product_id) WHERE is_primary;
CREATE INDEX products_in_category ON product_categories (category_id);

CREATE TABLE collections (
  id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  slug       text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
  status     text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'published', 'archived')),
  starts_at  timestamptz,
  ends_at    timestamptz
);
CREATE TABLE collection_translations (
  collection_id  bigint NOT NULL REFERENCES collections ON DELETE CASCADE,
  locale         text NOT NULL REFERENCES locales,
  name           text NOT NULL,
  intro          text,
  PRIMARY KEY (collection_id, locale)
);
CREATE TABLE collection_products (
  collection_id  bigint NOT NULL REFERENCES collections ON DELETE CASCADE,
  product_id     bigint NOT NULL REFERENCES products ON DELETE CASCADE,
  sort_order     integer NOT NULL DEFAULT 0,
  PRIMARY KEY (collection_id, product_id)
);
CREATE TABLE related_products (
  product_id  bigint NOT NULL REFERENCES products ON DELETE CASCADE,
  related_id  bigint NOT NULL REFERENCES products ON DELETE CASCADE,
  kind        text NOT NULL CHECK (kind IN ('complete_the_look', 'related')),
  sort_order  integer NOT NULL DEFAULT 0,
  PRIMARY KEY (product_id, related_id, kind),
  CHECK (product_id <> related_id)
);

CREATE TABLE product_option_types (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  product_id  bigint NOT NULL REFERENCES products ON DELETE CASCADE,
  code        text NOT NULL,
  sort_order  integer NOT NULL DEFAULT 0,
  UNIQUE (product_id, code)
);
CREATE TABLE product_option_values (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  option_type_id  bigint NOT NULL REFERENCES product_option_types ON DELETE CASCADE,
  code            text NOT NULL,
  label           jsonb NOT NULL,
  swatch_hex      text CHECK (swatch_hex ~ '^#[0-9A-Fa-f]{6}$'),
  sort_order      integer NOT NULL DEFAULT 0,
  UNIQUE (option_type_id, code)
);

CREATE TABLE product_variants (
  id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  public_id            uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
  product_id           bigint NOT NULL REFERENCES products ON DELETE RESTRICT,
  sku                  text NOT NULL UNIQUE,
  barcode              text,
  weight_grams         integer NOT NULL DEFAULT 0 CHECK (weight_grams >= 0),
  length_mm            integer CHECK (length_mm > 0),
  width_mm             integer CHECK (width_mm > 0),
  height_mm            integer CHECK (height_mm > 0),
  status               text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
  low_stock_threshold  integer NOT NULL DEFAULT 3 CHECK (low_stock_threshold >= 0)
);
CREATE INDEX variants_by_product ON product_variants (product_id);
CREATE TABLE variant_option_values (
  variant_id       bigint NOT NULL REFERENCES product_variants ON DELETE CASCADE,
  option_value_id  bigint NOT NULL REFERENCES product_option_values ON DELETE RESTRICT,
  PRIMARY KEY (variant_id, option_value_id)
);
CREATE TABLE product_attributes (
  product_id  bigint NOT NULL REFERENCES products ON DELETE CASCADE,
  name        text NOT NULL,
  value       text NOT NULL,
  PRIMARY KEY (product_id, name, value)
);

CREATE TABLE product_prices (
  id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  variant_id        bigint NOT NULL REFERENCES product_variants ON DELETE CASCADE,
  currency          char(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
  kind              text NOT NULL CHECK (kind IN ('base', 'scheduled')),
  amount_minor      bigint NOT NULL CHECK (amount_minor >= 0),
  compare_at_minor  bigint CHECK (compare_at_minor >= 0),
  starts_at         timestamptz,
  ends_at           timestamptz,
  CHECK ((kind = 'base' AND starts_at IS NULL AND ends_at IS NULL)
         OR (kind = 'scheduled' AND starts_at IS NOT NULL AND ends_at IS NOT NULL
             AND starts_at < ends_at)),
  CONSTRAINT no_overlapping_schedules
    EXCLUDE USING gist (variant_id WITH =, currency WITH =,
                        tstzrange(starts_at, ends_at) WITH &&)
    WHERE (kind = 'scheduled')
);
CREATE UNIQUE INDEX one_base_price ON product_prices (variant_id, currency) WHERE kind = 'base';

CREATE TABLE product_media (
  id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  product_id       bigint NOT NULL REFERENCES products ON DELETE CASCADE,
  variant_id       bigint REFERENCES product_variants ON DELETE SET NULL,
  media_type       text NOT NULL CHECK (media_type IN ('image', 'video', 'model', 'spin_frame')),
  object_key       text NOT NULL UNIQUE,  -- files live in object storage
  alt_text         jsonb NOT NULL DEFAULT '{}',
  sort_order       integer NOT NULL DEFAULT 0,
  poster_key       text,
  model_format     text CHECK (model_format IN ('glb', 'gltf')),
  file_size_bytes  bigint CHECK (file_size_bytes > 0),
  width            integer CHECK (width > 0),
  height           integer CHECK (height > 0),
  focal_x          numeric(4, 3) CHECK (focal_x BETWEEN 0 AND 1),
  focal_y          numeric(4, 3) CHECK (focal_y BETWEEN 0 AND 1),
  CHECK (media_type <> 'model' OR (poster_key IS NOT NULL AND model_format IS NOT NULL))
);
CREATE INDEX media_by_product ON product_media (product_id, sort_order);

-- Customers, carts, checkout ---------------------------------------------------

CREATE TABLE customers (
  id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  public_id         uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
  user_id           bigint UNIQUE REFERENCES users ON DELETE SET NULL,
  email_normalized  text NOT NULL CHECK (email_normalized = lower(btrim(email_normalized))),
  full_name         text,
  phone             text,
  locale            text NOT NULL DEFAULT 'id' REFERENCES locales,
  created_at        timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE customer_addresses (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  customer_id  bigint NOT NULL REFERENCES customers ON DELETE CASCADE,
  recipient    text NOT NULL,
  phone        text NOT NULL,
  line1        text NOT NULL,
  district     text NOT NULL,
  city         text NOT NULL,
  province     text NOT NULL,
  postal_code  text NOT NULL,
  country      char(2) NOT NULL DEFAULT 'ID',
  is_default   boolean NOT NULL DEFAULT false
);
CREATE INDEX addresses_by_customer ON customer_addresses (customer_id);

CREATE TABLE carts (
  id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  public_id         uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
  customer_id       bigint REFERENCES customers ON DELETE CASCADE,
  guest_token_hash  text UNIQUE,
  currency          char(3) NOT NULL,
  expires_at        timestamptz NOT NULL,
  created_at        timestamptz NOT NULL DEFAULT now(),
  CHECK (customer_id IS NOT NULL OR guest_token_hash IS NOT NULL)
);
CREATE TABLE cart_items (
  cart_id                    bigint NOT NULL REFERENCES carts ON DELETE CASCADE,
  variant_id                 bigint NOT NULL REFERENCES product_variants ON DELETE CASCADE,
  quantity                   integer NOT NULL CHECK (quantity BETWEEN 1 AND 99),
  unit_price_snapshot_minor  bigint NOT NULL,  -- display only; checkout recalculates
  PRIMARY KEY (cart_id, variant_id)
);

CREATE TABLE idempotency_records (
  scope            text NOT NULL,
  key              text NOT NULL CHECK (length(key) BETWEEN 8 AND 200),
  request_hash     text NOT NULL,
  response_status  integer,
  response_body    jsonb,
  expires_at       timestamptz NOT NULL,
  PRIMARY KEY (scope, key)
);

-- Orders and payments ----------------------------------------------------------

CREATE TABLE orders (
  id                    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  public_number         text NOT NULL UNIQUE,
  access_token_hash     text NOT NULL,  -- guest status page
  customer_id           bigint REFERENCES customers ON DELETE SET NULL,
  email                 text NOT NULL,
  status                text NOT NULL DEFAULT 'pending_payment' CHECK (status IN (
                          'pending_payment', 'paid', 'needs_review', 'processing', 'shipped',
                          'delivered', 'completed', 'cancelled', 'expired', 'refunded')),
  currency              char(3) NOT NULL,
  subtotal_minor        bigint NOT NULL CHECK (subtotal_minor >= 0),
  discount_minor        bigint NOT NULL DEFAULT 0 CHECK (discount_minor >= 0),
  shipping_minor        bigint NOT NULL DEFAULT 0 CHECK (shipping_minor >= 0),
  tax_minor             bigint NOT NULL DEFAULT 0 CHECK (tax_minor >= 0),
  tax_inclusive         boolean NOT NULL,
  total_minor           bigint NOT NULL CHECK (total_minor >= 0),
  shipping_address      jsonb NOT NULL,  -- snapshot
  shipping_method_code  text NOT NULL,
  locale                text NOT NULL REFERENCES locales,
  coupon_code           text,
  attribution           jsonb,
  created_at            timestamptz NOT NULL DEFAULT now(),
  updated_at            timestamptz NOT NULL DEFAULT now(),
  CHECK (discount_minor <= subtotal_minor),
  CONSTRAINT totals_add_up CHECK (
    total_minor = subtotal_minor - discount_minor + shipping_minor
                  + CASE WHEN tax_inclusive THEN 0 ELSE tax_minor END)
);
CREATE INDEX orders_queue ON orders (status, created_at DESC);
CREATE INDEX orders_by_customer ON orders (customer_id, created_at DESC);

CREATE TABLE order_items (
  id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id          bigint NOT NULL REFERENCES orders ON DELETE CASCADE,
  variant_id        bigint NOT NULL REFERENCES product_variants,
  product_name      text NOT NULL,  -- snapshots keep old orders correct
  variant_label     text NOT NULL,
  sku               text NOT NULL,
  unit_price_minor  bigint NOT NULL CHECK (unit_price_minor >= 0),
  quantity          integer NOT NULL CHECK (quantity BETWEEN 1 AND 99),
  discount_minor    bigint NOT NULL DEFAULT 0 CHECK (discount_minor >= 0),
  line_total_minor  bigint NOT NULL CHECK (line_total_minor >= 0),
  CHECK (line_total_minor = unit_price_minor * quantity - discount_minor)
);
CREATE INDEX items_by_order ON order_items (order_id);

CREATE TABLE order_status_history (
  id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id       bigint NOT NULL REFERENCES orders,
  from_status    text,
  to_status      text NOT NULL,
  actor_user_id  bigint REFERENCES users,
  reason         text,
  created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE checkout_sessions (
  id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  public_id        uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
  cart_id          bigint NOT NULL REFERENCES carts ON DELETE CASCADE,
  status           text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'completed', 'expired')),
  idempotency_key  text NOT NULL,
  request_hash     text NOT NULL,
  order_id         bigint UNIQUE REFERENCES orders,
  expires_at       timestamptz NOT NULL,
  UNIQUE (cart_id, idempotency_key)  -- a double click cannot create two orders
);

CREATE TABLE payments (
  id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  public_id            uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
  order_id             bigint NOT NULL REFERENCES orders,
  provider             text NOT NULL,
  reference            text NOT NULL UNIQUE,  -- our id, sent to the provider
  provider_payment_id  text,
  method               text NOT NULL,
  status               text NOT NULL DEFAULT 'created' CHECK (status IN (
                         'created', 'pending', 'authorized', 'paid', 'failed', 'expired',
                         'cancelled', 'partially_refunded', 'refunded', 'disputed')),
  amount_minor         bigint NOT NULL CHECK (amount_minor > 0),
  currency             char(3) NOT NULL,
  idempotency_key      text NOT NULL UNIQUE,
  expires_at           timestamptz,
  created_at           timestamptz NOT NULL DEFAULT now(),
  updated_at           timestamptz NOT NULL DEFAULT now(),
  UNIQUE (provider, provider_payment_id)
);
CREATE INDEX payments_by_order ON payments (order_id);

CREATE TABLE payment_events (
  id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  provider           text NOT NULL,
  provider_event_id  text NOT NULL,
  event_type         text NOT NULL,
  payment_id         bigint REFERENCES payments,
  verified_at        timestamptz NOT NULL,
  processing_status  text NOT NULL DEFAULT 'received'
                     CHECK (processing_status IN ('received', 'processed', 'ignored', 'failed')),
  safe_payload       jsonb NOT NULL,  -- redacted
  attempts           integer NOT NULL DEFAULT 0,
  last_error         text,
  received_at        timestamptz NOT NULL DEFAULT now(),
  UNIQUE (provider, provider_event_id)
);

CREATE TABLE refunds (
  id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  payment_id          bigint NOT NULL REFERENCES payments,
  amount_minor        bigint NOT NULL CHECK (amount_minor > 0),
  reason              text NOT NULL CHECK (length(btrim(reason)) >= 3),
  status              text NOT NULL DEFAULT 'requested'
                      CHECK (status IN ('requested', 'pending', 'succeeded', 'failed')),
  provider_refund_id  text,
  idempotency_key     text NOT NULL UNIQUE,
  created_by          bigint REFERENCES users,
  created_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE return_requests (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id     bigint NOT NULL REFERENCES orders,
  status       text NOT NULL DEFAULT 'requested'
               CHECK (status IN ('requested', 'approved', 'rejected', 'received', 'refunded')),
  reason       text NOT NULL,
  evidence     jsonb NOT NULL DEFAULT '[]',
  reviewed_by  bigint REFERENCES users,
  reviewed_at  timestamptz,
  refund_id    bigint REFERENCES refunds,
  created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE return_items (
  return_request_id  bigint NOT NULL REFERENCES return_requests ON DELETE CASCADE,
  order_item_id      bigint NOT NULL REFERENCES order_items,
  quantity           integer NOT NULL CHECK (quantity > 0),
  condition_note     text,
  restocked          boolean NOT NULL DEFAULT false,
  PRIMARY KEY (return_request_id, order_item_id)
);

-- Inventory -------------------------------------------------------------------

CREATE TABLE inventory_locations (
  id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  code  text NOT NULL UNIQUE,
  name  text NOT NULL
);
CREATE TABLE inventory_levels (
  variant_id    bigint NOT NULL REFERENCES product_variants,
  location_id   bigint NOT NULL REFERENCES inventory_locations,
  on_hand       integer NOT NULL DEFAULT 0 CHECK (on_hand >= 0),
  reserved      integer NOT NULL DEFAULT 0 CHECK (reserved >= 0),
  safety_stock  integer NOT NULL DEFAULT 0 CHECK (safety_stock >= 0),
  version       integer NOT NULL DEFAULT 1,
  updated_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (variant_id, location_id),
  CONSTRAINT no_overselling CHECK (reserved <= on_hand)
);
CREATE TABLE inventory_movements (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  variant_id      bigint NOT NULL REFERENCES product_variants,
  location_id     bigint NOT NULL REFERENCES inventory_locations,
  delta           integer NOT NULL CHECK (delta <> 0),
  reason          text NOT NULL CHECK (length(btrim(reason)) >= 3),
  reference_type  text,
  reference_id    text,
  actor_user_id   bigint REFERENCES users,
  created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE stock_reservations (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id     bigint NOT NULL REFERENCES orders,
  variant_id   bigint NOT NULL REFERENCES product_variants,
  location_id  bigint NOT NULL REFERENCES inventory_locations,
  quantity     integer NOT NULL CHECK (quantity > 0),
  expires_at   timestamptz NOT NULL,
  status       text NOT NULL DEFAULT 'active'
               CHECK (status IN ('active', 'committed', 'released', 'expired')),
  UNIQUE (order_id, variant_id, location_id)
);
CREATE INDEX reservations_due ON stock_reservations (expires_at) WHERE status = 'active';

-- Promotions ------------------------------------------------------------------

CREATE TABLE coupons (
  id                        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  code_normalized           text NOT NULL UNIQUE CHECK (code_normalized ~ '^[A-Z0-9_-]{3,32}$'),
  kind                      text NOT NULL CHECK (kind IN ('percent', 'fixed', 'free_shipping')),
  value                     bigint NOT NULL CHECK (value >= 0),
  currency                  char(3) NOT NULL,
  starts_at                 timestamptz,
  ends_at                   timestamptz,
  min_spend_minor           bigint NOT NULL DEFAULT 0 CHECK (min_spend_minor >= 0),
  max_discount_minor        bigint CHECK (max_discount_minor > 0),
  usage_limit_total         integer CHECK (usage_limit_total > 0),
  usage_limit_per_customer  integer CHECK (usage_limit_per_customer > 0),
  used_count                integer NOT NULL DEFAULT 0 CHECK (used_count >= 0),
  held_count                integer NOT NULL DEFAULT 0 CHECK (held_count >= 0),
  first_order_only          boolean NOT NULL DEFAULT false,
  stackable                 boolean NOT NULL DEFAULT false,
  status                    text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
  CHECK (kind <> 'percent' OR value BETWEEN 1 AND 10000),
  CHECK (kind <> 'fixed' OR value > 0),
  CHECK (starts_at IS NULL OR ends_at IS NULL OR starts_at < ends_at)
);
CREATE TABLE coupon_scopes (
  coupon_id    bigint NOT NULL REFERENCES coupons ON DELETE CASCADE,
  mode         text NOT NULL CHECK (mode IN ('include', 'exclude')),
  target_type  text NOT NULL CHECK (target_type IN ('product', 'category', 'collection')),
  target_id    bigint NOT NULL,
  PRIMARY KEY (coupon_id, mode, target_type, target_id)
);
CREATE TABLE coupon_redemptions (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  coupon_id       bigint NOT NULL REFERENCES coupons,
  order_id        bigint NOT NULL UNIQUE REFERENCES orders,  -- one coupon per order
  customer_key    text NOT NULL,  -- normalised email
  discount_minor  bigint NOT NULL CHECK (discount_minor >= 0),
  status          text NOT NULL DEFAULT 'held' CHECK (status IN ('held', 'consumed', 'released')),
  created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX redemptions_by_customer ON coupon_redemptions (coupon_id, customer_key)
  WHERE status <> 'released';
CREATE TABLE promotion_rules (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  kind         text NOT NULL CHECK (kind IN ('free_shipping', 'scheduled_discount')),
  priority     integer NOT NULL DEFAULT 0,
  eligibility  jsonb NOT NULL,  -- validated against a schema by the application
  starts_at    timestamptz,
  ends_at      timestamptz,
  status       text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled'))
);

-- Shipping and fulfilment -----------------------------------------------------

CREATE TABLE shipping_zones (
  id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name  text NOT NULL
);
CREATE TABLE shipping_zone_regions (
  id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  zone_id        bigint NOT NULL REFERENCES shipping_zones ON DELETE CASCADE,
  country        char(2) NOT NULL,
  province       text,
  city           text,
  postal_prefix  text
);
CREATE TABLE shipping_methods (
  id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  code           text NOT NULL UNIQUE,
  name           jsonb NOT NULL,
  kind           text NOT NULL CHECK (kind IN ('manual', 'aggregator')),
  handling_days  integer NOT NULL DEFAULT 1 CHECK (handling_days >= 0),
  status         text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled'))
);
CREATE TABLE shipping_rates (
  id                        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  method_id                 bigint NOT NULL REFERENCES shipping_methods ON DELETE CASCADE,
  zone_id                   bigint NOT NULL REFERENCES shipping_zones ON DELETE CASCADE,
  currency                  char(3) NOT NULL,
  price_minor               bigint NOT NULL CHECK (price_minor >= 0),
  min_weight_g              integer NOT NULL DEFAULT 0 CHECK (min_weight_g >= 0),
  max_weight_g              integer CHECK (max_weight_g > min_weight_g),
  free_from_subtotal_minor  bigint CHECK (free_from_subtotal_minor >= 0),
  eta_days_min              integer CHECK (eta_days_min >= 0),
  eta_days_max              integer CHECK (eta_days_max >= eta_days_min)
);
CREATE TABLE shipments (
  id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id         bigint NOT NULL REFERENCES orders,
  provider         text NOT NULL,
  tracking_number  text,
  status           text NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending', 'shipped', 'delivered', 'returned')),
  shipped_at       timestamptz,
  delivered_at     timestamptz
);
CREATE INDEX shipments_by_tracking ON shipments (tracking_number);
CREATE TABLE shipment_events (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  shipment_id  bigint NOT NULL REFERENCES shipments ON DELETE CASCADE,
  external_id  text NOT NULL,
  status       text NOT NULL,
  occurred_at  timestamptz NOT NULL,
  UNIQUE (shipment_id, external_id)  -- tracking updates are idempotent
);

-- CMS, marketing, background work ---------------------------------------------

CREATE TABLE pages (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  slug        text NOT NULL UNIQUE,
  kind        text NOT NULL CHECK (kind IN ('home', 'policy', 'landing', 'generic')),
  status      text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'published', 'archived')),
  publish_at  timestamptz
);
CREATE TABLE page_translations (
  page_id          bigint NOT NULL REFERENCES pages ON DELETE CASCADE,
  locale           text NOT NULL REFERENCES locales,
  title            text NOT NULL,
  blocks           jsonb NOT NULL DEFAULT '[]',
  seo_title        text,
  seo_description  text,
  published        boolean NOT NULL DEFAULT false,
  PRIMARY KEY (page_id, locale)
);
CREATE TABLE navigation_menus (
  id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  code  text NOT NULL UNIQUE
);
CREATE TABLE navigation_items (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  menu_id     bigint NOT NULL REFERENCES navigation_menus ON DELETE CASCADE,
  parent_id   bigint REFERENCES navigation_items ON DELETE CASCADE,
  label       jsonb NOT NULL,
  href        text NOT NULL,
  sort_order  integer NOT NULL DEFAULT 0
);
CREATE TABLE campaigns (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  code          text NOT NULL UNIQUE,
  utm_campaign  text,
  starts_at     timestamptz,
  ends_at       timestamptz
);
CREATE TABLE campaign_landing_pages (
  campaign_id  bigint NOT NULL REFERENCES campaigns ON DELETE CASCADE,
  page_id      bigint NOT NULL REFERENCES pages ON DELETE CASCADE,
  PRIMARY KEY (campaign_id, page_id)
);
CREATE TABLE consent_records (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  subject_key     text NOT NULL,
  purpose         text NOT NULL CHECK (purpose IN ('essential', 'analytics', 'advertising')),
  granted         boolean NOT NULL,
  policy_version  text NOT NULL,
  locale          text NOT NULL REFERENCES locales,
  created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE attribution_touches (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  anonymous_id  text NOT NULL,
  touch         text NOT NULL CHECK (touch IN ('first', 'last')),
  utm           jsonb NOT NULL DEFAULT '{}',
  click_ids     jsonb NOT NULL DEFAULT '{}',
  landing_path  text,
  created_at    timestamptz NOT NULL DEFAULT now(),
  expires_at    timestamptz NOT NULL
);
CREATE TABLE integration_configs (  -- public identifiers only
  provider       text PRIMARY KEY,
  enabled        boolean NOT NULL DEFAULT false,
  public_config  jsonb NOT NULL DEFAULT '{}',
  updated_by     bigint REFERENCES users
);
CREATE TABLE provider_credentials (  -- AES-GCM ciphertext; the key is not here
  provider     text NOT NULL,
  environment  text NOT NULL CHECK (environment IN ('sandbox', 'live')),
  name         text NOT NULL,
  ciphertext   bytea NOT NULL,
  updated_by   bigint REFERENCES users,
  updated_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (provider, environment, name)
);
CREATE TABLE outbox (  -- written in the same transaction as the change it reports
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  topic         text NOT NULL,
  payload       jsonb NOT NULL,
  available_at  timestamptz NOT NULL DEFAULT now(),
  attempts      integer NOT NULL DEFAULT 0,
  processed_at  timestamptz,
  last_error    text,
  created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX outbox_pending ON outbox (available_at) WHERE processed_at IS NULL;
CREATE TABLE email_messages (
  id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  template             text NOT NULL,
  locale               text NOT NULL REFERENCES locales,
  recipient            text NOT NULL,
  status               text NOT NULL DEFAULT 'queued'
                       CHECK (status IN ('queued', 'sent', 'failed', 'bounced')),
  provider_message_id  text,
  attempts             integer NOT NULL DEFAULT 0,
  created_at           timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE slug_redirects (
  entity_type  text NOT NULL CHECK (entity_type IN ('product', 'category', 'collection', 'page')),
  old_slug     text NOT NULL,
  new_slug     text NOT NULL,
  PRIMARY KEY (entity_type, old_slug),
  CHECK (old_slug <> new_slug)
);

-- Triggers --------------------------------------------------------------------

CREATE TRIGGER users_touch BEFORE UPDATE ON users
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER products_touch BEFORE UPDATE ON products
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER orders_touch BEFORE UPDATE ON orders
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER payments_touch BEFORE UPDATE ON payments
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER audit_logs_append_only BEFORE UPDATE OR DELETE ON audit_logs
  FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER audit_logs_no_truncate BEFORE TRUNCATE ON audit_logs
  FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE TRIGGER movements_append_only BEFORE UPDATE OR DELETE ON inventory_movements
  FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER movements_no_truncate BEFORE TRUNCATE ON inventory_movements
  FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE TRIGGER history_append_only BEFORE UPDATE OR DELETE ON order_status_history
  FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER history_no_truncate BEFORE TRUNCATE ON order_status_history
  FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE TRIGGER consent_append_only BEFORE UPDATE OR DELETE ON consent_records
  FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER consent_no_truncate BEFORE TRUNCATE ON consent_records
  FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();

-- Atomic operations. Call each inside the caller's transaction. -----------------

-- All-or-nothing stock hold. Rows are locked in variant order, so two orders that
-- share items cannot deadlock. Raises insufficient_stock or already_reserved.
CREATE FUNCTION reserve_stock(p_order_id bigint, p_location_id bigint, p_ttl interval)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE
  item record;
BEGIN
  FOR item IN
    SELECT variant_id, sum(quantity)::integer AS quantity
      FROM order_items WHERE order_id = p_order_id
     GROUP BY variant_id ORDER BY variant_id
  LOOP
    UPDATE inventory_levels
       SET reserved = reserved + item.quantity, version = version + 1, updated_at = now()
     WHERE variant_id = item.variant_id AND location_id = p_location_id
       AND on_hand - reserved - safety_stock >= item.quantity;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'insufficient_stock' USING DETAIL = item.variant_id::text;
    END IF;
    INSERT INTO stock_reservations (order_id, variant_id, location_id, quantity, expires_at)
    VALUES (p_order_id, item.variant_id, p_location_id, item.quantity, now() + p_ttl)
    ON CONFLICT (order_id, variant_id, location_id) DO UPDATE
      SET quantity = excluded.quantity, expires_at = excluded.expires_at, status = 'active'
      WHERE stock_reservations.status IN ('released', 'expired');
    IF NOT FOUND THEN
      RAISE EXCEPTION 'already_reserved' USING DETAIL = item.variant_id::text;
    END IF;
  END LOOP;
END $$;

-- Turn holds into a sale. A second call changes nothing and returns 0.
CREATE FUNCTION commit_reservation(p_order_id bigint)
RETURNS integer LANGUAGE plpgsql AS $$
DECLARE
  held record;
  lines integer := 0;
BEGIN
  FOR held IN
    SELECT id, variant_id, location_id, quantity FROM stock_reservations
     WHERE order_id = p_order_id AND status = 'active'
     ORDER BY variant_id FOR UPDATE
  LOOP
    UPDATE inventory_levels
       SET on_hand = on_hand - held.quantity, reserved = reserved - held.quantity,
           version = version + 1, updated_at = now()
     WHERE variant_id = held.variant_id AND location_id = held.location_id;
    UPDATE stock_reservations SET status = 'committed' WHERE id = held.id;
    INSERT INTO inventory_movements
      (variant_id, location_id, delta, reason, reference_type, reference_id)
    VALUES (held.variant_id, held.location_id, -held.quantity, 'sale', 'order', p_order_id::text);
    lines := lines + 1;
  END LOOP;
  RETURN lines;
END $$;

CREATE FUNCTION release_reservation(p_order_id bigint, p_outcome text DEFAULT 'released')
RETURNS integer LANGUAGE plpgsql AS $$
DECLARE
  held record;
  lines integer := 0;
BEGIN
  IF p_outcome NOT IN ('released', 'expired') THEN
    RAISE EXCEPTION 'bad_outcome';
  END IF;
  FOR held IN
    SELECT id, variant_id, location_id, quantity FROM stock_reservations
     WHERE order_id = p_order_id AND status = 'active'
     ORDER BY variant_id FOR UPDATE
  LOOP
    UPDATE inventory_levels
       SET reserved = reserved - held.quantity, version = version + 1, updated_at = now()
     WHERE variant_id = held.variant_id AND location_id = held.location_id;
    UPDATE stock_reservations SET status = p_outcome WHERE id = held.id;
    lines := lines + 1;
  END LOOP;
  RETURN lines;
END $$;

-- Count a coupon use when checkout starts. The UPDATE locks the coupon row, which
-- serialises concurrent holds, including the per-customer count that follows.
CREATE FUNCTION hold_coupon(p_coupon_id bigint, p_order_id bigint,
                            p_customer_key text, p_discount bigint)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE
  per_customer integer;
BEGIN
  UPDATE coupons SET held_count = held_count + 1
   WHERE id = p_coupon_id AND status = 'active'
     AND (usage_limit_total IS NULL OR used_count + held_count < usage_limit_total)
  RETURNING usage_limit_per_customer INTO per_customer;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'coupon_unavailable';
  END IF;
  IF per_customer IS NOT NULL AND per_customer <= (
       SELECT count(*) FROM coupon_redemptions
        WHERE coupon_id = p_coupon_id AND customer_key = p_customer_key
          AND status <> 'released') THEN
    RAISE EXCEPTION 'coupon_customer_limit';
  END IF;
  INSERT INTO coupon_redemptions (coupon_id, order_id, customer_key, discount_minor)
  VALUES (p_coupon_id, p_order_id, p_customer_key, p_discount);
END $$;

-- Payment received. A late payment re-consumes a released hold: the customer has
-- already paid the discounted price, even if that goes one over the limit.
CREATE FUNCTION consume_coupon(p_order_id bigint)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE
  redemption record;
BEGIN
  SELECT id, coupon_id, status INTO redemption FROM coupon_redemptions
   WHERE order_id = p_order_id FOR UPDATE;
  IF NOT FOUND OR redemption.status = 'consumed' THEN
    RETURN;
  END IF;
  UPDATE coupons
     SET used_count = used_count + 1,
         held_count = held_count - (redemption.status = 'held')::integer
   WHERE id = redemption.coupon_id;
  UPDATE coupon_redemptions SET status = 'consumed' WHERE id = redemption.id;
END $$;

CREATE FUNCTION release_coupon(p_order_id bigint)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE
  released_coupon bigint;
BEGIN
  UPDATE coupon_redemptions SET status = 'released'
   WHERE order_id = p_order_id AND status = 'held'
  RETURNING coupon_id INTO released_coupon;
  IF FOUND THEN
    UPDATE coupons SET held_count = held_count - 1 WHERE id = released_coupon;
  END IF;
END $$;

-- Expire unpaid orders. Safe to run from several workers at once. Payment
-- handlers lock the order row first, so expiry and payment cannot interleave.
CREATE FUNCTION expire_reservations(p_now timestamptz DEFAULT now(), p_limit integer DEFAULT 100)
RETURNS SETOF bigint LANGUAGE plpgsql AS $$
DECLARE
  due record;
BEGIN
  FOR due IN
    SELECT o.id FROM orders o
     WHERE o.status = 'pending_payment' AND EXISTS (
             SELECT 1 FROM stock_reservations r
              WHERE r.order_id = o.id AND r.status = 'active' AND r.expires_at <= p_now)
     ORDER BY o.id LIMIT p_limit
     FOR UPDATE OF o SKIP LOCKED
  LOOP
    PERFORM release_reservation(due.id, 'expired');
    PERFORM release_coupon(due.id);
    UPDATE orders SET status = 'expired' WHERE id = due.id;
    INSERT INTO order_status_history (order_id, from_status, to_status, reason)
    VALUES (due.id, 'pending_payment', 'expired', 'reservation expired');
    RETURN NEXT due.id;
  END LOOP;
END $$;

-- True the first time an event is seen. In the same transaction as the handling,
-- so a failed attempt can be retried.
CREATE FUNCTION claim_payment_event(p_provider text, p_event_id text,
                                    p_type text, p_payload jsonb)
RETURNS boolean LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO payment_events (provider, provider_event_id, event_type, verified_at, safe_payload)
  VALUES (p_provider, p_event_id, p_type, now(), p_payload)
  ON CONFLICT (provider, provider_event_id) DO NOTHING;
  RETURN FOUND;
END $$;

-- Record a refund request without ever exceeding what was paid.
CREATE FUNCTION request_refund(p_payment_id bigint, p_amount bigint, p_reason text,
                               p_key text, p_actor bigint DEFAULT NULL)
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
  paid record;
  existing record;
  already bigint;
  new_id bigint;
BEGIN
  SELECT amount_minor, status INTO paid FROM payments WHERE id = p_payment_id FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'payment_not_found';
  END IF;
  SELECT id, payment_id, amount_minor INTO existing FROM refunds WHERE idempotency_key = p_key;
  IF FOUND THEN
    IF existing.payment_id <> p_payment_id OR existing.amount_minor <> p_amount THEN
      RAISE EXCEPTION 'idempotency_conflict';
    END IF;
    RETURN existing.id;
  END IF;
  IF paid.status NOT IN ('paid', 'partially_refunded') THEN
    RAISE EXCEPTION 'payment_not_refundable';
  END IF;
  SELECT coalesce(sum(amount_minor), 0) INTO already FROM refunds
   WHERE payment_id = p_payment_id AND status <> 'failed';
  IF already + p_amount > paid.amount_minor THEN
    RAISE EXCEPTION 'refund_exceeds_payment';
  END IF;
  INSERT INTO refunds (payment_id, amount_minor, reason, idempotency_key, created_by)
  VALUES (p_payment_id, p_amount, p_reason, p_key, p_actor)
  RETURNING id INTO new_id;
  RETURN new_id;
END $$;
