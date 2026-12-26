# Architecture

## Gambaran

```
Pembeli / Admin
      │ HTTPS
 Cloudflare (CDN, WAF)
      │
    Caddy (TLS, header)
      │
 FastAPI (Uvicorn) ──── PostgreSQL ──── Worker (job dari tabel `jobs`)
      │                                   │
      ├── Gateway pembayaran ◄── webhook  ├── Email
      ├── Agregator ongkir                ├── Meta / TikTok event server
      └── Penyimpanan media               └── Kedaluwarsa pesanan, rekonsiliasi
         (disk lokal → S3/R2)
```

Monolit modular. Satu repo, satu image Docker, dua proses (web dan worker).

## Alasan pilihan

| Pilihan | Alasan |
|---|---|
| SSR Jinja2 + HTMX | Cepat di HP dari iklan, SEO dan pratinjau tautan langsung jalan, tanpa build framework |
| CSS tanpa framework | Kecil, tema cukup ganti custom properties, tampilan tidak seragam dengan template |
| Antrean di Postgres (`FOR UPDATE SKIP LOCKED`) | Satu komponen lebih sedikit; ganti ke Redis bila terbukti perlu |
| Adapter gateway dan kurir | Ganti penyedia tanpa mengubah checkout |

## Struktur folder

```
app/
  main.py            # pembuatan app, middleware, router
  config.py          # hanya variabel environment
  db.py
  cli.py             # create-owner, rotate-key, dll.
  worker.py
  core/              # security, csrf, crypto, money, i18n, ratelimit, errors
  modules/
    auth/  audit/  settings/  theme/  media/
    catalog/  cart/  checkout/  orders/  vouchers/
    payments/
      providers/     # base.py, midtrans.py, manual_transfer.py, (doku.py)
    shipping/
      providers/     # base.py, biteship.py, flat_rate.py
    marketing/  notifications/
  templates/         # shop/, admin/, partials/, email/
  static/            # css/, js/, fonts/
  locales/           # id/, en/
migrations/
tests/               # unit/, integration/, e2e/
docker-compose.yml  Dockerfile  Caddyfile  .env.example
```

Isi tiap modul seperlunya: `models.py`, `schemas.py`, `service.py`, `routes_shop.py`, `routes_admin.py`. Jangan membuat file kosong untuk "kelengkapan".

## Aturan lapisan
- `routes` → `service` → `models`. Route tidak berisi logika bisnis.
- Provider gateway/kurir hanya bicara ke API luar. Mereka tidak menulis database.
- Modul lain dipanggil lewat `service`, bukan query langsung ke tabelnya.
- Panggilan HTTP keluar memakai `httpx.AsyncClient` dengan timeout eksplisit, dan tidak dilakukan di dalam transaksi database yang memegang lock.

## Alur checkout

1. Browser mengirim form checkout + `idempotency_key`.
2. Service menghitung ulang harga, voucher, ongkir.
3. Satu transaksi: kunci baris varian dan voucher, buat `order` + `order_items`, pesan stok, catat pemakaian voucher, buat `payment` berstatus `pending`.
4. Setelah commit, panggil gateway untuk membuat tagihan, simpan referensinya.
5. Kalau gateway gagal, pesanan tetap ada dan pembeli bisa coba lagi atau ganti metode.
6. Webhook → verifikasi → perbarui status → antre job (email, event iklan).

## Pengaturan dari admin
- Tabel `settings` (grup, key, JSON, penanda secret).
- Tiap grup punya model Pydantic: `store`, `theme`, `payments`, `shipping`, `marketing`, `locale`, `notifications`, `security`. Tidak ada akses key string bebas di luar modul settings.
- Cache di memori dengan nomor versi di database supaya semua proses ikut berubah.
- Nilai secret dienkripsi (`MultiFernet`, kunci dari env).

## Tema
- Admin memilih preset atau warna. Server memvalidasi `#RRGGBB` dan rasio kontras.
- CSS disajikan sebagai `/theme.css?v=<hash>` dengan cache panjang. Tidak ada CSS bebas yang diketik admin.
- Teks di atas warna utama (hitam/putih) dipilih otomatis.

## Media
- Validasi tipe dari isi file, batas ukuran dan dimensi, lalu encode ulang dengan Pillow (buang EXIF).
- Varian 400/800/1600 px WebP (AVIF bila didukung). `srcset` dan dimensi eksplisit.
- Frame 360°: 24–36 file, lebar 900 px, urutan dari nama file, bisa diurutkan ulang.
- GLB: maks 5 MB, cek header, sarankan kompresi Meshopt/Draco.
- Admin mengecilkan gambar di browser sebelum upload dan mengunggah satu per satu dengan coba-ulang.

## Frontend
- HTMX dengan `allowEval=false` dan `allowScriptTags=false`.
- JS per fitur sebagai ES module: `spin-viewer.js`, `variant-picker.js`, `cart.js`, `payment-status.js`.
- `spin-viewer.js` ditulis sendiri (canvas atau `<img>`), tanpa library.
- View Transitions API sebagai peningkatan; halaman tetap normal tanpanya.
- Status pembayaran: polling HTMX tiap 5 detik lalu melambat, berhenti saat status final.

## Environment

```
APP_ENV, BASE_URL, APP_SECRET_KEY, APP_ENCRYPTION_KEY,
DATABASE_URL, MEDIA_ROOT (atau S3_*), SMTP_*, TRUSTED_PROXIES
```
Kunci gateway, ongkir, dan pixel diisi lewat admin, bukan env.

## Deploy
Docker Compose: `web`, `worker`, `db`, `caddy`. Migrasi dijalankan sebagai langkah terpisah sebelum web baru naik. Endpoint `/healthz` (proses hidup) dan `/readyz` (database tersambung). Log JSON tanpa data pribadi, pelacak error, dan alert bila job atau webhook menumpuk.

## Testing
- Unit: perhitungan harga, voucher, state machine pembayaran, signature.
- Integrasi: dengan Postgres asli (bukan SQLite), termasuk dua checkout berebut stok terakhir.
- E2E (Playwright): beli sampai halaman bayar, login admin + TOTP, ubah tema.
- Gateway diuji di sandbox; test otomatis memakai respons rekaman.
