# Design: "Nila & Meteran"

Arah ini usulan sampai merek toko ditentukan. Dunia rujukannya adalah ruang jahit: celup nila, pita ukur, label baju, foto produk di latar studio. Produk yang menonjol, antarmuka diam.

## Satu elemen khas: pita ukur
- Pemutar 360° punya pita ukur kuning di bawah foto. Garis tiap 10°, angka tiap 90°. Digeser untuk memutar.
- Pemilih ukuran memakai skala yang sama untuk menampilkan lebar dada dan panjang dalam cm.
- Kuning hanya untuk pita ini dan penanda diskon. Tidak untuk hiasan lain.

## Warna (token)

| Token | Nila (default) | Monokrom | Pandan |
|---|---|---|---|
| `--c-bg` | `#F4F5F3` | `#F5F5F5` | `#F2F5F1` |
| `--c-surface` | `#FFFFFF` | `#FFFFFF` | `#FFFFFF` |
| `--c-ink` | `#171F3A` | `#141414` | `#14261D` |
| `--c-muted` | `#555D75` | `#5C5C5C` | `#4F6157` |
| `--c-primary` | `#27368F` | `#141414` | `#1D5C42` |
| `--c-on-primary` | `#FFFFFF` | `#FFFFFF` | `#FFFFFF` |
| `--c-accent` | `#F2C230` | `#D92D20` | `#C9E265` |
| `--c-on-accent` | `#171F3A` | `#FFFFFF` | `#14261D` |

Tambahan tetap: `--c-line #D8DBE2`, `--c-success #1F7A4D`, `--c-danger #B3261E`.
Semua pasangan teks di tabel sudah dihitung ≥ 4,5:1. Aksen tidak dipakai sebagai warna teks di atas latar terang.

**Dari admin:** pilih preset atau ubah `primary`, `accent`, `bg`. Sistem menghitung `on-*`, menolak kombinasi dengan kontras teks < 4,5:1, menampilkan pratinjau, dan menyediakan "kembalikan ke default".

## Tipografi
Satu keluarga: **Archivo** variable (bobot + lebar), OFL, di-host sendiri, subset Latin, `font-display: swap`.

| Peran | Lebar | Bobot | Ukuran |
|---|---|---|---|
| Judul besar | 115 | 750 | `clamp(1.75rem, 6vw, 3rem)` |
| Judul bagian | 108 | 700 | 1,375rem |
| Isi | 100 | 400 | 1rem, line-height 1,55 |
| Label, keterangan | 92 | 500 | 0,875rem |
| Harga | 100 | 700 | angka tabular |

Huruf kalimat biasa. Tidak ada label kapital berspasi.

## Bentuk dan ruang
- Skala jarak: 4, 8, 12, 16, 24, 32, 48, 72.
- Sudut: foto 2px, tombol dan input 6px, swatch warna bulat.
- Bayangan hanya untuk lapisan yang benar-benar melayang (bar beli, drawer, dialog).
- Rata kiri. Lebar maksimum 1280px; teks bacaan maksimum 68 karakter.
- Daftar produk tanpa kotak kartu: foto 4:5, nama, harga. 2 kolom di HP, 4 di desktop.

## Gerak

`--dur-fast: 120ms; --dur: 220ms; --dur-slow: 360ms; --ease: cubic-bezier(.2,.8,.2,1)`

| Gerak | Pemicu |
|---|---|
| Putaran produk dengan inersia ringan | Geser |
| Putar kecil 30° sekali, tanda bisa diputar | Sekali saat produk pertama tampil |
| Foto dari daftar membesar ke halaman produk (View Transition) | Klik produk |
| Penanda ukuran bergeser di pita | Pilih ukuran |
| Drawer keranjang | Tambah ke keranjang |
| Centang tergambar | Pembayaran lunas |

Hanya `transform` dan `opacity`. `prefers-reduced-motion`: semua di atas jadi perpindahan langsung, putaran tetap bisa digeser.

## Dilarang (tanda desain asal jadi)
- Gradasi hiasan, efek kaca, glow, blob
- Semua section fade-up, semua kartu terangkat saat hover
- Kartu seragam bersudut besar dengan bayangan abu-abu
- Emoji sebagai ikon
- Label kecil di atas setiap judul, nomor 01/02/03 untuk hal yang bukan urutan
- Panah "→" di tombol
- Testimoni, angka, atau urgensi karangan
- Popup diskon saat halaman baru dibuka

Ikon: satu set SVG inline konsisten (mis. Lucide atau Phosphor), hanya yang dipakai.

## Aksesibilitas
Fokus keyboard selalu terlihat, target sentuh ≥ 44px, warna bukan satu-satunya penanda (swatch punya nama), pemutar punya `role="slider"` dengan label sudut, semua foto punya teks alternatif.
