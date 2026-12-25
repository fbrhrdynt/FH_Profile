# PRD: Toko Online

Versi 1.0, 26 Desember 2026

## 1. Tujuan
- Pembeli dari iklan bisa memilih produk dan membayar dalam waktu singkat di HP.
- Pemilik bisa menjalankan toko tanpa menyentuh kode: produk, stok, pesanan, voucher, pembayaran, ongkir, tema, bahasa.
- Biaya operasional rendah dan data pelanggan dikuasai sendiri.

Yang diukur: rasio lihat produk → keranjang → checkout → lunas, per sumber iklan.

## 2. Lingkup

| MVP (rilis pertama) | Sesudah MVP | Tidak dikerjakan |
|---|---|---|
| Katalog, varian, stok | Akun pembeli (login tanpa password via email) | Marketplace multi-penjual |
| Preview foto + 360° | Model 3D GLB | Aplikasi mobile native |
| Checkout tamu | Ulasan dari pembeli terverifikasi | Multi mata uang |
| Gateway pertama + transfer manual | Gateway kedua | Menyimpan data kartu |
| Ongkir otomatis + resi | Flash sale terjadwal | |
| Voucher | Pengingat keranjang tertinggal (dengan persetujuan) | |
| Admin + 2FA + audit log | Notifikasi WhatsApp | |
| id + en, tema warna | Bahasa tambahan | |
| Pixel + event server + feed katalog | Laporan penjualan lanjutan | |

## 3. Fitur dan kriteria terima

### F-01 Katalog
Beranda, kategori, pencarian, filter ukuran/warna/harga, urutkan.
- Halaman dirender di server dan bisa dibaca tanpa JavaScript.
- Produk habis tetap terlihat, ditandai jelas, tidak bisa dibeli.

### F-02 Halaman produk
Galeri, varian warna dan ukuran, harga, harga coret (hanya bila benar pernah berlaku), stok, tabel ukuran dalam cm, bahan, cara rawat, berat, estimasi ongkir.
- Ganti warna mengganti foto/putaran warna itu.
- Tombol beli tetap terjangkau di bagian bawah layar HP.

### F-03 Preview putar
- **Putaran 360°** dari 24–36 foto. Geser dengan jari, mouse, atau panah keyboard.
- Frame pertama tampil sebagai foto biasa; sisanya dimuat setelah disentuh atau saat browser senggang. Pada `Save-Data`, hanya setelah disentuh.
- **3D (GLB)** opsional per produk memakai `<model-viewer>`, dimuat hanya bila ada file dan diminta.
- Kalau tidak ada keduanya, tampil galeri biasa.

Catatan untuk pemilik: putaran 360° butuh foto dari sudut berjarak sama (meja putar atau manekin, posisi kamera dan lampu tetap). Model 3D pakaian yang bagus harus dibuat atau dipindai secara terpisah, jadi mulai dari 360°.

### F-04 Keranjang
- Tersimpan di server, bertahan 30 hari.
- Perubahan harga atau stok diberitahukan sebelum checkout.

### F-05 Checkout tamu
Satu halaman: kontak (nama, email, HP), alamat, kurir, voucher, metode bayar, ringkasan.
- Total dihitung ulang di server setiap perubahan.
- Klik ganda atau koneksi putus tidak membuat dua pesanan (idempotency key).
- Stok dipesan saat pesanan dibuat dan dilepas saat kedaluwarsa.

### F-06 Pembayaran
QRIS, virtual account, kartu, e-wallet, transfer manual. Detail di `PAYMENTS.md`.
- Halaman bayar menampilkan nominal, batas waktu, instruksi, dan status yang memperbarui sendiri.
- QRIS punya tombol **Simpan gambar QR**, karena pembeli di HP tidak bisa memindai layarnya sendiri.
- Admin bisa menyalakan/mematikan dan mengurutkan metode.

### F-07 Pengiriman
- Ongkir real-time dari agregator (kandidat: Biteship atau Komerce/RajaOngkir), dengan cache.
- Cadangan: tarif tetap per wilayah bila API gagal.
- Admin mengisi resi; pembeli melihat status.
- Aturan gratis ongkir (minimal belanja, batas subsidi, wilayah).

### F-08 Voucher
- Jenis: persen, nominal, gratis ongkir.
- Syarat: minimal belanja, maksimal potongan, kuota total, kuota per pembeli (email/HP), periode, produk/kategori tertentu.
- Maksimal satu voucher produk dan satu voucher ongkir per pesanan.
- Kuota aman saat dipakai bersamaan.

### F-09 Pesanan
- Status: `pending_payment → paid → processing → shipped → completed`, plus `cancelled`, `expired`, `refunded`.
- Lacak pesanan lewat tautan bertoken acak, atau nomor pesanan + email.
- Email: pesanan dibuat, lunas, dikirim.
- Invoice bisa dicetak.

### F-10 Retur dan refund
Pembeli menghubungi lewat kontak toko; admin mencatat retur, refund penuh/sebagian, dan pengembalian stok.

### F-11 Admin

| Menu | Isi |
|---|---|
| Ringkasan | Pesanan perlu ditangani, penjualan, stok menipis, transfer menunggu verifikasi |
| Pesanan | Cari, filter, ubah status, resi, cetak label/invoice, refund |
| Produk | Produk, varian, foto, frame 360°, GLB, SEO, draft/aktif/arsip, impor CSV |
| Stok | Penyesuaian dengan alasan, riwayat |
| Voucher | Buat, jadwalkan, nonaktifkan, lihat pemakaian |
| Pembayaran | Gateway, kunci (write-only), mode sandbox/live, metode, urutan, masa berlaku, rekening manual |
| Pengiriman | Alamat asal, kurir aktif, tarif cadangan, gratis ongkir |
| Tampilan | Preset dan warna, logo, favicon, font dari daftar, susunan beranda, pratinjau |
| Pengaturan toko | Nama, kontak, sosial media, bahasa, halaman legal, pesan pengumuman, mode tutup |
| Marketing | ID pixel, token event server, feed katalog, laporan UTM |
| Pengguna | Undang, peran (owner, manager, staff), reset 2FA |
| Audit | Siapa mengubah apa dan kapan |

### F-12 Multi bahasa
Lihat `I18N.md`.

### F-13 Halaman legal
Syarat & ketentuan, privasi, pengiriman, retur/refund, kontak. Bisa diedit di admin, per bahasa.

## 4. Non-fungsional

**Anggaran performa** (HP Android kelas menengah, jaringan 4G):

| Metrik | Batas |
|---|---|
| LCP | ≤ 2,5 detik |
| INP | ≤ 200 ms |
| CLS | ≤ 0,1 |
| JS halaman produk (gzip, di luar model-viewer dan pixel) | ≤ 70 KB |
| CSS (gzip) | ≤ 40 KB |
| Muatan awal halaman produk | ≤ 1 MB |

- Aksesibilitas WCAG 2.2 AA.
- SEO: sitemap, canonical, hreflang, data terstruktur Product, Open Graph.
- Backup database harian di lokasi terpisah, dengan uji restore.

## 5. Perlu dikonfirmasi pemilik

| Keputusan | Default yang dipakai |
|---|---|
| Nama, logo, gaya merek | Placeholder, tema "Nila" |
| Gateway pertama | Midtrans (lihat `PAYMENTS.md`) |
| Agregator ongkir | Biteship |
| Jenis usaha (perorangan/CV/PT, mikro/kecil) | Belum diketahui; memengaruhi verifikasi gateway dan tarif QRIS |
| Hosting | 1 VPS region Jakarta atau Singapura + Cloudflare |
| Produk digital atau hanya fisik | Hanya fisik |

## 6. Checklist non-teknis (pemilik, sebelum live)
- [ ] NIB dan legalitas usaha
- [ ] Daftar PSE Lingkup Privat ke Komdigi (umumnya wajib untuk web dengan keranjang dan pembayaran)
- [ ] Domain dan email toko
- [ ] Akun gateway terverifikasi (OTP pendaftaran mungkin butuh sinyal, urus saat di darat)
- [ ] Teks halaman legal ditinjau, termasuk kewajiban UU Pelindungan Data Pribadi
- [ ] Foto produk dan frame 360°
