# Keputusan yang mengubah rancangan awal

Tanggal 26 Desember 2026.

| Rancangan | Yang dibangun | Alasan |
|---|---|---|
| Docker Compose + Caddy | systemd `onlinestore-v2` (port 3246) + nginx yang sudah ada | VPS bersama tidak memakai Docker dan RAM-nya sempit |
| Domain sendiri | Sub-path `/klype` di opsdev.febro.id lewat `BASE_PATH` | Permintaan pemilik. Pindah domain cukup ubah `BASE_URL`, `BASE_PATH`, dan nginx |
| Cookie `__Host-` | `__Secure-` dengan `Path=/klype` | `__Host-` mewajibkan `Path=/`, padahal domain dipakai bersama situs lain |
| Worker proses terpisah | Tugas di dalam proses web, dijaga advisory lock | Hemat RAM. `python -m app.worker` tetap bisa dijalankan sendiri |
| Tabel `jobs` | Belum dibuat | Belum ada email atau event iklan yang perlu diantre |
| `<model-viewer>` untuk GLB | Three.js (`frontend/viewer3d.js`), dimuat setelah halaman tenang | Permintaan pemilik. Satu penampil untuk baju contoh dan GLB unggahan |
| `npx` / `uv` | `venv` + `requirements.lock` | `uv` tidak terpasang di server |

## Passkey
Diminta pemilik supaya tidak perlu membuka authenticator tiap masuk. Memakai pustaka `webauthn`. Passkey terikat ke domain (`febro.id`), jadi `PASSKEY_DOMAIN=febro.id` dipertahankan saat toko pindah ke opsdev.febro.id (31 Desember 2026). Di luar febro.id, passkey harus dipasang ulang. Selama itu password + TOTP tetap bisa dipakai.

## RajaOngkir (Komerce, API Shipping Cost)
Diminta pemilik, menggantikan Biteship. Dibaca dari https://rajaongkir.com/docs pada 26 Desember 2026.
- Endpoint: `destination/domestic-destination`, `calculate/domestic-cost`, `track/waybill`. Key dikirim di header `key`.
- API key diisi di admin, diuji, dienkripsi, dan hanya 4 karakter terakhir yang tampil.
- Kuota per paket tidak tertulis di dokumentasi. Karena itu hasil pencarian disimpan 30 hari, ongkir 6 jam (berat dibulatkan ke atas per 100 gram), dan pelacakan 2 jam. Jumlah permintaan hari ini tampil di admin.
- Bila API gagal, kuotanya habis, atau belum disetel, tarif per wilayah dipakai.
- Alamat pada pesanan diambil dari jawaban RajaOngkir yang disimpan (`places`), bukan dari browser.
- Berbeda dari dokumentasi: key yang salah dijawab 400, bukan 401.
- Belum pernah diuji dengan API key asli.

## Yang ditambahkan di atas v1
Promo berjadwal, catatan refund, voucher per kategori dan pesanan pertama, PPN yang sudah termasuk, padanan produk, terlaris dari penjualan nyata, saran pencarian, filter warna, pencari ukuran, pesan lagi, pesanan saya, lacak paket, staf, kategori, ekspor CSV, label kirim, riwayat tema.

## Foto dan 3D contoh
18 produk contoh memakai foto Unsplash (`app/seed/PHOTOS.md`). Tiga di antaranya punya model 3D dari v1 yang bukan pindaian produknya, dan halaman menyebutkan itu.

## Arti "mode contoh"
Pemberitahuan di atas halaman dan `noindex`. Matikan di Pengaturan toko setelah produk, rekening, dan halaman legal diganti yang asli.
