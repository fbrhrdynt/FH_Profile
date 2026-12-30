# Toko Online v2, gaya Klype (nama toko diatur dari admin)

Toko online fashion (baju dan produk lain) dengan FastAPI. Pembeli kebanyakan datang dari iklan Instagram/TikTok, memakai HP, sering di in-app browser. Bahasa awal: Indonesia (default) dan Inggris.

## Baca sebelum mengerjakan

| Kalau mengerjakan | Baca |
|---|---|
| Apa pun | `docs/PRD.md`, `docs/ROADMAP.md` |
| Struktur kode, modul, deploy | `docs/ARCHITECTURE.md` |
| Model, migrasi, query | `docs/DATABASE.md` |
| Checkout, pembayaran, webhook | `docs/PAYMENTS.md`, `docs/SECURITY.md` |
| Halaman, komponen, gaya | `PRODUCT.md`, `DESIGN.md`, `docs/UI.md` |
| Teks UI, konten dwibahasa | `docs/I18N.md` |
| Pixel, feed katalog, UTM | `docs/MARKETING.md` |

## Stack (jangan diganti tanpa persetujuan pemilik)

- Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2 (async, asyncpg), Alembic, PostgreSQL 16+
- Jinja2 (server-side rendering), HTMX, modul JavaScript vanilla. Tanpa React/Vue dan tanpa Tailwind
- CSS tulis tangan dengan custom properties dan `@layer`
- Worker Python terpisah dengan antrean di tabel Postgres (belum perlu Redis)
- `uv` untuk dependensi, `ruff`, `mypy`, `pytest`, Playwright, Docker Compose, Caddy

## Aturan yang tidak boleh dilanggar

1. Harga, diskon, ongkir, dan total selalu dihitung di server. Nilai dari browser tidak dipercaya.
2. Uang disimpan sebagai integer rupiah. Tidak pernah float.
3. Status "lunas" hanya berasal dari webhook terverifikasi yang dicek ulang ke API gateway, atau verifikasi admin untuk transfer manual. Redirect browser bukan bukti bayar.
4. Data kartu tidak pernah menyentuh server ini.
5. Secret gateway dienkripsi di database, tidak pernah dirender ulang ke HTML atau masuk log.
6. Semua POST memakai CSRF (kecuali webhook, yang diverifikasi signature). Admin masuk dengan passkey (verifikasi pengguna wajib) atau password + TOTP.
7. Semua teks UI lewat i18n. Semua warna lewat token CSS.
8. Untuk API pihak ketiga (Midtrans, DOKU, RajaOngkir, Meta, TikTok), baca dokumentasi resmi terbaru sebelum menulis integrasi. Jangan menulis dari ingatan.
9. Jangan menyatakan selesai untuk sesuatu yang belum dijalankan dan diuji. Sebutkan apa yang belum.
10. Jangan membuat testimoni, rating, stok menipis, atau hitung mundur palsu.

## Cara kerja

- Kerjakan satu fase `docs/ROADMAP.md` dalam satu waktu. Tulis rencana singkat dulu.
- Bertanya dulu kalau ambigu dan menyangkut uang, data pelanggan, keamanan, atau penghapusan data. Selain itu, ambil pilihan wajar dan catat.
- Commit kecil per perubahan yang utuh.
- Kalau keputusan berubah, perbarui dokumennya di commit yang sama.
- Sebelum menutup tugas, jalankan skill `no-slop` (`.claude/skills/no-slop`).

## Perintah

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.lock
.venv/bin/alembic upgrade head
.venv/bin/python -m app.cli seed                 # katalog contoh, hanya bila kosong
.venv/bin/python -m app.cli create-owner EMAIL   # tautan sekali pakai, berlaku 48 jam
.venv/bin/pytest                                 # memakai database onlinestore_v2_test
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy app tests
(cd frontend && npm install && npm run build)    # hanya bila viewer3d.js berubah
sudo systemctl restart onlinestore-v2               # menerapkan perubahan kode
```

Folder ini langsung dipakai produksi (opsdev.febro.id/klype, port 3246, database `onlinestore_v2`). Jinja membaca template langsung dari sini, jadi kerjakan perubahan besar di salinan. Database produksi tidak boleh direset. Mesinnya berasal dari `/opt/febro/fh/onlinestore/v1`; keduanya berdiri sendiri dan perbaikan harus dipasang di dua tempat.

Tambahan v2 dan alasannya ada di `docs/DECISIONS.md`.

## Definisi selesai

- [ ] Kriteria terima di PRD terpenuhi
- [ ] Ada test untuk perilaku baru, termasuk jalur gagal
- [ ] `pytest`, `ruff`, `mypy` lolos
- [ ] Halaman dicek di lebar 360 px dan desktop, dengan keyboard, dan reduced motion
- [ ] Teks tersedia dalam `id` dan `en`
- [ ] Anggaran performa tidak terlampaui

## Konteks pemilik

Pemilik mengelola toko dari internet satelit (latensi tinggi, IP terbaca Singapura) tanpa sinyal SMS. Akibatnya: 2FA memakai aplikasi authenticator, admin tidak memblokir IP luar Indonesia, halaman admin ringan, dan upload tahan koneksi putus.
