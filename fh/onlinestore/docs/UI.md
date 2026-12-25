# UI

Gaya: lihat `../DESIGN.md`. Semua wireframe adalah HP 360px.

## Peta halaman

```
/{locale}/                      beranda
/{locale}/c/{slug}              kategori
/{locale}/p/{slug}              produk (tujuan utama iklan)
/{locale}/search
/{locale}/cart
/{locale}/checkout
/{locale}/pay/{token}           instruksi bayar
/{locale}/order/{token}         status pesanan
/{locale}/pages/{slug}          legal, kontak
/admin/...                      admin
/webhooks/...  /feeds/...  /theme.css  /sitemap.xml
```

## Beranda
Hero adalah produk unggulan yang bisa diputar, bukan banner slogan.

```
┌──────────────────────┐
│ Logo        ID ▾  🛒 │
├──────────────────────┤
│                      │
│   [produk, putar]    │
│ |‧‧‧‧|‧‧‧‧|‧‧‧‧|‧‧‧ │  ← pita ukur
│ Kemeja Linen Nila    │
│ Rp189.000   [Lihat]  │
├──────────────────────┤
│ Baru datang          │
│ [foto]     [foto]    │
│ nama       nama      │
│ harga      harga     │
├──────────────────────┤
│ Kategori, kontak     │
└──────────────────────┘
```
(Ikon di wireframe diganti SVG di kode.)

Susunan blok beranda (hero, deret produk, kategori, banner) diatur di admin.

## Produk

```
┌──────────────────────┐
│ ‹ Kembali         🛒 │
│                      │
│    [viewer 4:5]      │
│ |‧‧‧‧|‧▼‧‧|‧‧‧‧|‧‧‧ │
│ [360°] [Foto] [3D]   │  tampil sesuai media
├──────────────────────┤
│ Kemeja Linen Nila    │
│ Rp189.000            │
│ Warna: Nila  ● ○ ○   │
│ Ukuran [S][M][L][XL] │
│ M: dada 54, panj. 72 │
│ Stok tersedia        │
│ Ongkir ke [kode pos] │
│ Bahan · Rawat · Retur│  accordion
├──────────────────────┤
│ [ Beli sekarang ] [+]│  menempel bawah
└──────────────────────┘
```
Desktop: viewer kiri (7 kolom), detail kanan (5 kolom, sticky).

## Checkout

```
┌──────────────────────┐
│ Ringkasan  Rp204.000▾│
├──────────────────────┤
│ Kontak               │
│  Nama / Email / HP   │
│ Alamat               │
│  Cari kecamatan...   │
│ Kurir                │
│  ◉ Reguler  Rp15.000 │
│ Voucher [____][Pakai]│
│ Bayar dengan         │
│  ◉ QRIS              │
│  ○ Virtual account   │
│  ○ Kartu / e-wallet  │
├──────────────────────┤
│ [ Bayar Rp204.000 ]  │
└──────────────────────┘
```
Satu kolom. `autocomplete` dan `inputmode` diisi. Error muncul di bawah field, isian tidak hilang.

## Halaman bayar

```
┌──────────────────────┐
│ Bayar Rp204.000      │
│ Selesaikan dalam 14:32│  batas waktu asli
│      [  QR  ]        │
│ [ Simpan gambar QR ] │
│ 1. Buka app bank     │
│ 2. Pilih bayar QRIS  │
│ 3. Ambil dari galeri │
│ Menunggu pembayaran… │
│ Ganti metode         │
└──────────────────────┘
```

## Admin
- Sidebar di desktop, menu bawah/drawer di HP.
- Daftar berupa tabel padat (di HP jadi baris ringkas), filter tersimpan di URL, paginasi server.
- Form produk: simpan draft otomatis di browser, indikator "Tersimpan", upload per file dengan progres dan coba lagi.
- Tampilan: kontrol di kiri, pratinjau toko di kanan (bingkai HP).
- Kunci rahasia: field kosong, keterangan "tersimpan, berakhiran ab12".
- Aksi berbahaya meminta konfirmasi yang menyebut objeknya.

## Komponen dan state

Setiap komponen interaktif punya state: default, hover, fokus, aktif, nonaktif, memuat, error, kosong.

| Komponen | Catatan |
|---|---|
| SpinViewer | memuat: frame pertama tetap tampil + progres di pita |
| VariantPicker | kombinasi habis dicoret, bukan disembunyikan |
| CartDrawer | fokus terperangkap, Esc menutup |
| PaymentStatus | diumumkan lewat `aria-live` |
| Toast | untuk konfirmasi saja, error penting tetap di halaman |

## Teks

| Konteks | id | en |
|---|---|---|
| Tombol utama produk | Beli sekarang | Buy now |
| Tambah | Tambah ke keranjang | Add to cart |
| Toast | Ditambahkan ke keranjang | Added to cart |
| Keranjang kosong | Keranjang masih kosong. Lihat produk terbaru. | Your cart is empty. See new arrivals. |
| Voucher gagal | Voucher ini butuh belanja minimal {amount}. | This voucher needs a minimum spend of {amount}. |
| Stok habis | Ukuran {size} habis. Pilih ukuran lain. | Size {size} is sold out. Pick another size. |
