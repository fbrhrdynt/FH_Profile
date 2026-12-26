---
name: no-slop
description: Periksa perubahan kode, teks, dan UI proyek ini dari pola asal jadi sebelum menyatakan tugas selesai.
---

# no-slop

Periksa hanya yang berubah di tugas ini (`git diff` dan file baru). Perbaiki, jalankan ulang test, lalu laporkan singkat.

## Kode
- Komentar yang mengulang isi baris. Simpan komentar yang menjelaskan alasan.
- `try/except` yang menelan error, atau `except Exception` tanpa penanganan nyata
- Pengecekan untuk kondisi yang sudah dijamin tipe atau validasi
- Abstraksi, opsi konfigurasi, atau kelas "untuk nanti"
- Fungsi ganda untuk hal yang sama; file tampungan `utils.py`/`helpers.py`
- `Any`, `# type: ignore`, `noqa` tanpa alasan
- Kode mati, `print`, TODO tanpa konteks
- Stub yang mengembalikan data palsu tetapi terlihat selesai
- Dependensi baru yang bisa diganti beberapa baris
- Test yang hanya memastikan tidak crash, atau mem-mock bagian yang sedang diuji

## Keamanan dan uang
- Harga/total dari input browser dipakai?
- Route admin tanpa cek peran? POST tanpa CSRF?
- Secret atau data pribadi masuk log atau HTML?
- Uang dalam float?

## Teks
- Kata kosong: "premium", "terbaik", "revolusioner", "seamless", "solusi lengkap"
- Angka, testimoni, atau urgensi karangan
- Tombol yang tidak menyebut aksinya
- Teks hardcode di luar i18n; terjemahan `en` atau `id` hilang

## UI
- Cek daftar "Dilarang" di `DESIGN.md`
- Hex langsung di CSS komponen
- State kosong, memuat, dan error belum ada
- Buka di 360px; coba dengan keyboard; aktifkan reduced motion

## Laporan
Tiga bagian pendek: diperbaiki, sengaja dibiarkan (dengan alasan), belum diuji.
