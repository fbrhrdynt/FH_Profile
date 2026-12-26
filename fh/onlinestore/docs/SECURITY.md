# Security

Acuan: OWASP ASVS level 2.

## Ancaman utama

| Ancaman | Kontrol |
|---|---|
| Ambil alih akun admin | Argon2id, TOTP wajib, rate limit, lockout bertahap, notifikasi login baru |
| Ubah harga/total dari browser | Semua dihitung server |
| Webhook palsu | Signature + cek status API + cocokkan nominal |
| Rekening/kunci gateway diganti penyusup | Konfirmasi ulang dengan passkey atau password + TOTP, email ke owner, audit log |
| Intip pesanan orang lain | Token acak 128-bit, tidak ada akses lewat id berurutan |
| Voucher/stok diperebutkan | Lock baris dan constraint database |
| Upload berbahaya | Cek isi file, encode ulang, tolak SVG, simpan tanpa hak eksekusi |
| XSS / injection | Autoescape Jinja, sanitasi rich text (allowlist), query berparameter, CSP |
| Spam checkout menghabiskan stok | Rate limit, batas qty, masa pesan stok pendek, Turnstile bila perlu |

## Admin
- Owner pertama dibuat lewat CLI; password diketik interaktif, tidak pernah di argumen atau env.
- Passkey (WebAuthn) adalah cara masuk utama. Verifikasi pengguna diwajibkan, jadi satu passkey menggantikan password + TOTP. Tiap challenge sekali pakai, berlaku 5 menit, dan terikat ke tujuannya (masuk, konfirmasi, daftar).
- Menambah atau menampilkan rekening, menghapus passkey, dan membuat kode cadangan butuh konfirmasi identitas dalam 5 menit terakhir. Memasang passkey menerima login yang baru saja dilakukan (10 menit).
- TOTP tetap ada sebagai cadangan, didaftarkan saat login pertama. Kode cadangan sekali pakai. **Tidak memakai SMS.**
- Sesi di server; cookie `Secure`, `HttpOnly`, `SameSite=Lax`, prefix `__Host-`. Idle 30 menit, maksimum 12 jam, bisa dicabut.
- Peran dicek di server pada setiap route admin, default ditolak.
- Tidak ada pemblokiran berdasarkan negara atau kunci sesi ke satu IP (koneksi satelit bisa berganti IP).

## Aplikasi
- CSRF token pada semua form dan request HTMX.
- Header: CSP dengan nonce (tanpa `unsafe-inline`/`unsafe-eval`), HSTS, `X-Content-Type-Options`, `Referrer-Policy`, `frame-ancestors 'none'`. Domain pixel dan gateway masuk CSP hanya bila fiturnya aktif.
- `/docs`, `/redoc`, `/openapi.json` mati di produksi.
- Rate limit: login, TOTP, voucher, checkout, lacak pesanan, upload bukti.
- Pesan error ke pengguna tanpa stack trace.
- Impor/ekspor CSV dicegah dari formula injection.

## Secret
- `APP_ENCRYPTION_KEY` hanya di server; rotasi dengan `MultiFernet`.
- `.env` tidak masuk git. Pasang secret scanning.
- Log menyaring password, token, kunci, signature, dan data pribadi.

## Data pribadi (UU PDP 27/2022)
- Kumpulkan hanya yang dibutuhkan untuk mengirim pesanan.
- Persetujuan terpisah untuk marketing dan pixel.
- Sediakan permintaan akses/hapus data.
- Akses data pelanggan dan ekspor tercatat di audit log.

## Server
SSH pakai key, firewall hanya 80/443/SSH, database tidak terbuka ke internet, container non-root, backup terenkripsi di lokasi lain, update dependensi rutin (`pip-audit`).

## Sebelum live
- [ ] Skenario di `PAYMENTS.md` lolos di sandbox
- [ ] Coba akses route admin dengan setiap peran dan tanpa login
- [ ] Scan dependensi dan secret bersih
- [ ] Restore backup pernah dicoba
- [ ] Kunci sandbox sudah diganti live, `APP_ENV=production`
