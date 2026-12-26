# Marketing: Instagram, TikTok, dan iklan lain

Nama event, parameter, dan versi API diambil dari dokumentasi resmi Meta dan TikTok saat implementasi.

## Pelacakan

| Momen | Browser (pixel) | Server |
|---|---|---|
| Lihat produk | ya | opsional |
| Tambah keranjang | ya | ya |
| Mulai checkout | ya | ya |
| Pilih pembayaran | ya | opsional |
| Pembelian | ya, di halaman status | ya, **hanya setelah lunas terverifikasi** |

- Meta Pixel + Conversions API; TikTok Pixel + Events API.
- `event_id` yang sama di browser dan server untuk deduplikasi.
- Email/HP yang dikirim ke platform dinormalisasi dan di-hash sesuai spesifikasi mereka.
- Event server lewat job dengan coba-ulang; kegagalan tidak boleh mengganggu checkout.
- Pixel dimuat hanya setelah persetujuan, secara `async`.

## Atribusi
Simpan `utm_*`, `fbclid`, `ttclid`, halaman masuk, dan waktu pada kunjungan pertama dan terakhir; salin ke `orders.utm`. Admin melihat pesanan lunas dan omzet per kampanye.

Format tautan iklan:
`/id/p/{slug}?utm_source=tiktok&utm_medium=paid&utm_campaign={nama}&utm_content={kreatif}`

## Feed katalog
`/feeds/meta.csv` dan `/feeds/tiktok.csv` dibuat dari produk aktif: id varian, grup produk, judul, deskripsi, ketersediaan, harga, tautan, gambar, warna, ukuran. Kolom wajib mengikuti spesifikasi masing-masing platform.

## Halaman tujuan iklan
- Open Graph lengkap (judul, gambar 1200px, harga).
- Iklan produk mendarat di halaman produk itu, bukan beranda.
- Kode voucher bisa dipasang lewat tautan (`?voucher=KODE`), divalidasi server.
- Tidak ada popup yang menutupi produk.

## In-app browser (wajib diuji di HP asli)
Instagram dan TikTok membuka tautan di browser tanam. Periksa:
- [ ] Geser 360° tidak bentrok dengan scroll halaman (`touch-action: pan-y`)
- [ ] Redirect pembayaran dan kembali ke toko
- [ ] Deep link e-wallet
- [ ] Simpan gambar QR; sediakan petunjuk tahan-untuk-simpan bila unduhan diblokir
- [ ] Keyboard tidak menutupi tombol checkout
- [ ] Keranjang bertahan saat pindah ke browser biasa lewat tautan pesanan
