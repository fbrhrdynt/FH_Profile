# Skill dan alat bantu

Skill pihak ketiga bisa berisi skrip dan hook. Baca isinya sebelum memasang, dan jangan pasang banyak yang fungsinya tumpang tindih.

## Sudah disertakan
`.claude/skills/no-slop`: pemeriksaan kode, teks, dan UI khusus proyek ini. Langsung aktif.

## Disarankan

### Impeccable (desain UI)
https://github.com/pbakaus/impeccable
```
/plugin marketplace add pbakaus/impeccable
/plugin                      # lalu install Impeccable
```
Atau dari root proyek: `npx impeccable install`.

- `PRODUCT.md` dan `DESIGN.md` sudah ada. Jangan biarkan `/impeccable init` atau `document` menimpanya.
- Berguna: `/impeccable critique`, `audit`, `polish`, `adapt`, `optimize`.
- Deteksi otomatis: `npx impeccable detect http://localhost:8000`

### Skill resmi Anthropic
https://github.com/anthropics/skills
```
/plugin marketplace add anthropics/skills
/plugin install example-skills@anthropic-agent-skills
```
Yang dicari: `frontend-design` (arah desain) dan `webapp-testing` (uji dengan Playwright). Cek daftarnya setelah terpasang.

### antislop (opsional)
https://github.com/miqdadbadjuber/anti-slop
```
/plugin marketplace add https://github.com/miqdadbadjuber/anti-slop
/plugin install antislop@anti-slop
```
Mencakup UI, teks, komentar kode, aksesibilitas, dan layout HP. Ia penyaring, bukan penentu gaya. Mulai sesi baru setelah memasang.

## Referensi visual

### Uizze
https://uizze.com/
Kumpulan referensi UI, font, dan ikon untuk coding agent, ada juga UI Design MCP. Pakai untuk melihat pola checkout dan halaman produk yang nyata; jangan menyalin desain orang. Cek halaman harga sebelum berlangganan.

## Urutan pakai untuk pekerjaan UI
1. Baca `DESIGN.md` dan `docs/UI.md`
2. Bangun
3. `npx impeccable detect` + `/impeccable audit`
4. Skill `no-slop`

Kalau saran skill bertentangan dengan `DESIGN.md`, `DESIGN.md` yang berlaku.
