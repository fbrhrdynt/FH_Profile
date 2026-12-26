# Roadmap

Satu fase per sesi (atau beberapa sesi). Lanjut hanya bila kriteria fase sebelumnya lolos.

## Status 26 Desember 2026

| Fase | Selesai | Belum |
|---|---|---|
| 0-2 | Semua dari v1, tampilan LABEL 01, foto asli, kategori dan staf dari admin | Uji di HP asli dan in-app browser |
| 3 | Keranjang, checkout, voucher, promo, RajaOngkir + tarif cadangan | Uji RajaOngkir dengan API key asli |
| 4 | Transfer manual, verifikasi, catatan refund | Midtrans (QRIS, VA, kartu), webhook, email |
| 5 | Pesanan, resi, lacak paket, label, CSV, tema, halaman legal, UTM | Pixel, event server, feed katalog |
| 6 | | Backup harian, checklist rilis |

## Fase 0: Fondasi
- [ ] Struktur proyek, `pyproject.toml`, Docker Compose, `.env.example`, `.gitignore`
- [ ] Konfigurasi, database, Alembic, logging, `/healthz`, `/readyz`
- [ ] Layout dasar, token CSS, `/theme.css`, i18n id/en
- [ ] CI: ruff, mypy, pytest
**Lolos:** `docker compose up` menampilkan halaman kosong dwibahasa; test hijau.

## Fase 1: Admin aman dan katalog
- [ ] Login, TOTP, kode cadangan, sesi, CSRF, rate limit, peran, audit log, `create-owner`
- [ ] Produk, varian, stok, kategori, upload gambar
- [ ] Beranda, kategori, produk
**Lolos:** owner mengisi produk dari HP dan produk tampil di toko; route admin tertolak tanpa login.

## Fase 2: Preview 360° dan desain
- [ ] `spin-viewer.js`, pita ukur, upload frame
- [ ] Penerapan penuh `DESIGN.md`, View Transition
- [ ] `npx impeccable detect` dan cek anggaran performa
**Lolos:** putaran lancar di Android menengah; keyboard dan reduced motion berfungsi.

## Fase 3: Keranjang, checkout, ongkir, voucher
- [ ] Keranjang, checkout tamu, idempotency
- [ ] Adapter ongkir + tarif cadangan
- [ ] Voucher, pemesanan stok, job kedaluwarsa
**Lolos:** test perebutan stok terakhir dan kuota voucher hijau.

## Fase 4: Pembayaran
- [ ] Antarmuka provider, Midtrans sandbox (QRIS, VA, Snap)
- [ ] Webhook, state machine, rekonsiliasi
- [ ] Transfer manual + verifikasi
- [ ] Halaman pengaturan pembayaran, email
**Lolos:** semua skenario di `PAYMENTS.md`.

## Fase 5: Admin lengkap dan marketing
- [ ] Pesanan, resi, refund, laporan ringkas
- [ ] Tema dan pengaturan toko, halaman legal
- [ ] Pixel, event server, UTM, feed
**Lolos:** pemilik bisa mengganti warna, metode bayar, dan voucher tanpa kode.

## Fase 6: Rilis
- [ ] Checklist `SECURITY.md`, backup + uji restore
- [ ] Uji in-app browser (`MARKETING.md`)
- [ ] Transaksi live nominal kecil lalu refund

## Sesudahnya
Model 3D GLB, gateway kedua, akun pembeli, ulasan terverifikasi, flash sale, pengingat keranjang, WhatsApp.

## Prompt untuk tiap fase

```
Kerjakan Fase N di docs/ROADMAP.md. Baca CLAUDE.md dan dokumen yang relevan.
Tulis rencana singkat dulu, sebutkan asumsi dan pertanyaan, tunggu saya setuju.
Setelah selesai: jalankan test, lint, skill no-slop, lalu laporkan apa yang
sudah diuji dan apa yang belum.
```
