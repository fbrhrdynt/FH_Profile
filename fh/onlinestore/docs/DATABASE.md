# Database (PostgreSQL)

Konvensi: nama `snake_case`, `id` UUID, `created_at`/`updated_at` `timestamptz` UTC, uang `bigint` rupiah, status sebagai enum atau `text` + `CHECK`. Perubahan skema hanya lewat Alembic.

## Akun dan sistem

| Tabel | Kolom penting |
|---|---|
| `admin_users` | email (unik), password_hash, totp_secret_enc, role, is_active, locked_until |
| `admin_sessions` | token_hash, user_id, last_seen_at, expires_at, ip, user_agent |
| `recovery_codes` | user_id, code_hash, used_at |
| `audit_logs` | actor_id, action, entity, entity_id, before, after, ip, created_at (hanya insert) |
| `settings` | group, key, value jsonb, is_secret, updated_by. Unik (group, key) |
| `jobs` | type, payload, run_at, attempts, status, last_error, locked_at |
| `rate_limits` | key, window_start, count |

## Katalog

| Tabel | Kolom penting |
|---|---|
| `categories`, `category_translations` | parent_id, slug, position / locale, name |
| `products` | slug (unik), status `draft/active/archived`, category_id |
| `product_translations` | product_id, locale, name, description, material, care, seo_title, seo_description |
| `variants` | product_id, sku (unik), size, color_name, color_hex, price, compare_at_price, weight_gram, stock_on_hand, stock_reserved, measurements jsonb |
| `media` | product_id, color_name (nullable), kind `image/spin_frame/model_glb`, position, path, width, height, alt jsonb |
| `stock_movements` | variant_id, delta, reason, order_id, actor_id |

`CHECK (stock_on_hand >= 0 AND stock_reserved >= 0 AND stock_reserved <= stock_on_hand)`. Tersedia = `stock_on_hand - stock_reserved`.

## Transaksi

| Tabel | Kolom penting |
|---|---|
| `carts`, `cart_items` | token_hash, expires_at / variant_id, qty |
| `orders` | number (unik), public_token_hash, idempotency_key (unik), status, locale, contact jsonb, address jsonb, subtotal, product_discount, shipping_cost, shipping_discount, fee_total, grand_total, utm jsonb, consent jsonb, expires_at |
| `order_items` | order_id, variant_id, salinan nama/sku/harga, qty |
| `payments` | order_id, provider, method, provider_order_ref (unik per provider), amount, status, expires_at, instructions jsonb |
| `webhook_events` | provider, event_key, payload, signature_ok, processed_at, error. Unik (provider, event_key) |
| `manual_proofs` | payment_id, file_path, status, reviewed_by, note |
| `bank_accounts` | bank_name, account_number, holder_name, is_active |
| `refunds` | payment_id, amount, reason, status, actor_id |
| `shipments` | order_id, provider, courier, service, cost, tracking_number, status |
| `vouchers` | code (unik, tak peka huruf besar), kind, value, max_discount, min_spend, quota_total, quota_per_customer, used_count, starts_at, ends_at, is_active, scope jsonb |
| `voucher_redemptions` | voucher_id, order_id, customer_key, status `reserved/used/released` |

Total pesanan selalu memenuhi:
`grand_total = subtotal - product_discount + shipping_cost - shipping_discount + fee_total`

## Status

`orders.status`: `pending_payment`, `paid`, `processing`, `shipped`, `completed`, `cancelled`, `expired`, `refunded`
`payments.status`: `pending`, `review`, `paid`, `failed`, `expired`, `refunded`, `partially_refunded`

## Konkurensi

| Kejadian | Aksi (dalam satu transaksi) |
|---|---|
| Pesanan dibuat | `SELECT ... FOR UPDATE` varian (urut id), `stock_reserved += qty`, voucher `reserved` |
| Lunas | `stock_on_hand -= qty`, `stock_reserved -= qty`, voucher `used` |
| Kedaluwarsa/batal | `stock_reserved -= qty`, voucher `released`, `used_count` dikembalikan |
| Lunas setelah kedaluwarsa | Bila stok cukup, hidupkan pesanan; bila tidak, tandai perlu refund dan beri tahu admin |

## Indeks minimum
`products(status, category_id)`, `variants(product_id)`, `orders(status, created_at)`, `payments(order_id)`, `jobs(status, run_at)`, indeks pencarian teks pada `product_translations`.

## Retensi data
Keranjang kedaluwarsa dihapus otomatis. Bukti transfer dan data pribadi pesanan punya masa simpan yang bisa diatur; penghapusan atas permintaan pembeli menganonimkan data kontak tanpa merusak catatan keuangan.
