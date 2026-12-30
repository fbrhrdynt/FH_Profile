# Design: Klype

Gaya dari prototipe pemilik (`prototype/`), dengan foto asli menggantikan ilustrasi.

- **Logo:** Klype (Norwegia: jepitan). Batang huruf K adalah jepitan jemuran kuning. Berkas di `app/static/brand/`, dibuat oleh `scripts/build_logo.py`. Jangan ubah warna jepitan atau mengetik ulang nama sebagai teks di tempat logo muat.
- **Elemen khas:** tali jemuran. Foto produk dijepit dan berayun pelan di beranda, dan di deretan "Baru masuk". Ada tombol untuk menghentikan gerakan, dan reduced motion mematikannya.
- **Warna:** latar `#F6F5FE`, tinta `#17153B`, utama `#2F2DAA`, aksen `#FFC93C`, `#FF9DBD`, `#8EE0B4`. Semua dari `/theme.css`, diatur di admin. Teks di atas tiap pasangan minimal 4,5:1 dan ditolak bila kurang.
- **Huruf:** Archivo Black untuk judul, DM Sans untuk lainnya. Keduanya di-host sendiri.
- **Bentuk:** sudut besar, tombol berdiri di atas tepi padat dan turun saat ditekan.
- **Gerak yang menjawab sentuhan:** foto terbang ke tas saat ditambahkan, cap LUNAS, foto membesar ke halaman produk.
- **Foto:** 4:5, satu produk per foto, latar polos bila bisa. Foto kedua (dekat) muncul saat kursor di atas kartu.
- **3D dan 360°:** hanya dimuat setelah tombol Putar ditekan. Pita ukur kuning menjadi penggesernya.
- Checkout polos, tanpa hiasan.

Larangan umum tetap berlaku: tanpa testimoni, angka, atau urgensi karangan; tanpa emoji sebagai ikon; tanpa popup saat halaman dibuka.
