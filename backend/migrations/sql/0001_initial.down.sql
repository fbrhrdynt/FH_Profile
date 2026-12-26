-- Reverses 0001_initial. Destroys all data: take a backup first.
DROP TABLE IF EXISTS
  slug_redirects, email_messages, outbox, provider_credentials, integration_configs,
  attribution_touches, consent_records, campaign_landing_pages, campaigns,
  navigation_items, navigation_menus, page_translations, pages,
  shipment_events, shipments, shipping_rates, shipping_methods, shipping_zone_regions,
  shipping_zones, promotion_rules, coupon_redemptions, coupon_scopes, coupons,
  stock_reservations, inventory_movements, inventory_levels, inventory_locations,
  return_items, return_requests, refunds, payment_events, payments, checkout_sessions,
  order_status_history, order_items, orders, idempotency_records, cart_items, carts,
  customer_addresses, customers, product_media, product_prices, product_attributes,
  variant_option_values, product_variants, product_option_values, product_option_types,
  related_products, collection_products, collection_translations, collections,
  product_categories, product_translations, products, size_guides,
  category_translations, categories, themes, store_settings, audit_logs,
  mfa_recovery_codes, mfa_methods, auth_tokens, sessions, user_roles, role_permissions,
  permissions, roles, users, stores, locales
CASCADE;

DROP FUNCTION IF EXISTS
  request_refund(bigint, bigint, text, text, bigint),
  claim_payment_event(text, text, text, jsonb),
  expire_reservations(timestamptz, integer),
  release_coupon(bigint),
  consume_coupon(bigint),
  hold_coupon(bigint, bigint, text, bigint),
  release_reservation(bigint, text),
  commit_reservation(bigint),
  reserve_stock(bigint, bigint, interval),
  forbid_change(),
  set_updated_at();
