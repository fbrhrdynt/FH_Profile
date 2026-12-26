# Keputusan yang mengubah rancangan awal

Tanggal 26 Desember 2026.

| Rancangan | Yang dibangun | Alasan |
|---|---|---|
| Docker Compose + Caddy | systemd `onlinestore` (port 3245) + nginx yang sudah ada | VPS bersama tidak memakai Docker dan RAM-nya sempit |
| Domain sendiri | Sub-path `/fh/onlinestore/v1` lewat `BASE_PATH` | Permintaan pemilik. Pindah domain cukup ubah `BASE_URL`, `BASE_PATH`, dan nginx |
| Cookie `__Host-` | `__Secure-` dengan `Path=/fh/onlinestore/v1` | `__Host-` mewajibkan `Path=/`, padahal domain dipakai bersama situs lain |
| Worker proses terpisah | Tugas di dalam proses web, dijaga advisory lock | Hemat RAM. `python -m app.worker` tetap bisa dijalankan sendiri |
| Tabel `jobs` | Belum dibuat | Belum ada email atau event iklan yang perlu diantre |
| `<model-viewer>` untuk GLB | Three.js (`frontend/viewer3d.js`), dimuat setelah halaman tenang | Permintaan pemilik. Satu penampil untuk baju contoh dan GLB unggahan |
| `npx` / `uv` | `venv` + `requirements.lock` | `uv` tidak terpasang di server |

## Passkey
Diminta pemilik supaya tidak perlu membuka authenticator tiap masuk. Memakai pustaka `webauthn`. Passkey terikat ke domain (`febro.id`), jadi kalau toko pindah domain semua passkey harus dipasang ulang. Selama itu password + TOTP tetap bisa dipakai.

## Baju contoh 3D
`tools/garments` memotong pola, menjahit, dan menjatuhkan kain dengan simulasi, lalu menulis GLB. UV memakai cm pola, jadi motif mengikuti arah serat.
`photos.py` memotret tiap warna dengan penampil yang sama, sehingga pergantian foto ke 3D tidak terlihat.
Produk asli memakai foto, 24-36 frame 360°, atau GLB yang diunggah dari admin.

## Arti "mode contoh"
Pemberitahuan di atas halaman dan `noindex`. Matikan di Pengaturan toko setelah produk, rekening, dan halaman legal diganti yang asli.
