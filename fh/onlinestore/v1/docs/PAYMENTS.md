# Payments

## Biaya (dicek 26 Desember 2026, cek ulang sebelum mendaftar)

| Metode | Midtrans | DOKU | Xendit |
|---|---|---|---|
| Virtual account | Rp4.000 | Rp4.000 (BCA Rp4.500) | Rp9.000 + Rp4.000 biaya proses |
| Kartu | 2,9% + Rp2.000 | 2,8% + Rp2.000 | 2,9% + Rp2.000 + biaya proses |
| QRIS ≤ Rp100.000 | halaman harga masih menulis 0,7% | MDR 0%, merchant baru + Rp1.000 | MDR 0% + Rp4.000 biaya proses |
| QRIS > Rp100.000 (non-mikro) | 0,7% | 0,7% | 0,7% + Rp4.000 |

- Tarif Midtrans belum termasuk PPN kecuali QRIS, GoPay, ShopeePay.
- Menurut Bank Indonesia, sejak 1 Oktober 2026 MDR QRIS 0% sampai Rp100.000 untuk semua kategori, dan sampai Rp500.000 untuk usaha mikro. MDR tidak boleh dibebankan ke pembeli.
- Angka DOKU dan Xendit berasal dari ringkasan pihak ketiga, bukan halaman resmi.

Sumber: https://midtrans.com/id/biaya · https://www.bi.go.id/id/publikasi/ruang-media/cerita-bi/pages/mdr-qris.aspx · https://help.xendit.co/hc/en-us/articles/59516240127129-Xendit-Pricing-Policy · https://shipbill.io/blog/payments-in-indonesia-selling-abroad · https://startupik.com/payment-gateway-for-startups-in-indonesia/

**Keputusan default:** Midtrans sebagai gateway pertama (VA tarif tetap, tidak mencantumkan biaya proses tambahan, ada sandbox). DOKU kandidat kedua. Sebelum daftar, tanyakan ke Midtrans tarif QRIS ≤ Rp100.000 untuk akun toko.

## Metode

| Metode | Integrasi MVP |
|---|---|
| QRIS | Core API, QR tampil di halaman toko, bisa disimpan |
| Virtual account | Core API, nomor VA + cara bayar per bank |
| Kartu, e-wallet | Snap mode redirect (bukan popup, sering bermasalah di in-app browser) |
| Transfer manual | Bawaan sistem, verifikasi admin |

Metode yang muncul = didukung adapter **dan** aktif di akun merchant **dan** dinyalakan di admin.

## Yang bisa diatur di admin
Aktif/nonaktif gateway dan metode, urutan, label, masa berlaku per metode, batas nominal, mode sandbox/live, server key dan client key (write-only, hanya tampil 4 karakter terakhir), tombol uji koneksi, rekening transfer manual, biaya layanan per metode (terkunci 0 untuk QRIS; disarankan 0 untuk semua, cek perjanjian gateway untuk kartu).

Menambah **penyedia baru** butuh adapter baru di kode. Admin hanya mengatur penyedia yang adapternya sudah ada.

## Antarmuka adapter

```python
class PaymentProvider(Protocol):
    code: str

    def methods(self) -> list[MethodInfo]: ...
    async def create_charge(self, req: ChargeRequest) -> ChargeResult: ...
    async def get_status(self, provider_ref: str) -> ProviderStatus: ...
    async def cancel(self, provider_ref: str) -> None: ...
    def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> WebhookEvent: ...
```
`parse_webhook` melempar error bila signature tidak sah. Refund ditambahkan ke antarmuka saat dikerjakan.

`provider_order_ref` unik per percobaan bayar: `<nomor-pesanan>-<urutan>`.

## Webhook

Endpoint: `POST /webhooks/payments/{provider}`.

1. Baca body mentah, batasi ukurannya.
2. Verifikasi signature dengan perbandingan waktu konstan. Untuk Midtrans: `SHA512(order_id + status_code + gross_amount + server_key)`. Konfirmasikan di dokumentasi resmi saat implementasi.
3. Simpan ke `webhook_events`. Duplikat dibalas 200 tanpa diproses ulang, kecuali pemrosesan sebelumnya gagal.
4. Cek status langsung ke API gateway.
5. Cocokkan referensi **dan nominal** dengan `payments`.
6. Kunci baris payment, jalankan transisi, commit.
7. Email dan event iklan dikirim lewat job.

Pemetaan Midtrans: `settlement` → paid; `capture` + fraud `accept` → paid; `capture` + `challenge` → review; `pending` → pending; `deny`/`cancel` → failed; `expire` → expired; `refund`/`partial_refund` → refunded/partially_refunded.

## Transisi yang diizinkan

```
pending → review | paid | failed | expired
review  → paid | failed
failed  → paid        (pembeli mencoba lagi pada tagihan yang sama)
expired → paid        (pembayaran terlambat, lihat DATABASE.md)
paid    → partially_refunded → refunded
```
Selain itu diabaikan dan dicatat. Notifikasi yang datang terbalik tidak boleh menurunkan `paid`.

## Transfer manual
- Opsi kode unik 1–999 ditambahkan ke nominal, tercatat sebagai `fee_total` dan ditampilkan jelas.
- Pembeli mengunggah bukti (gambar, encode ulang, penyimpanan privat) → `review`.
- Admin mencocokkan dengan mutasi bank, lalu setujui atau tolak dengan alasan. Bukti saja tidak cukup.

## Rekonsiliasi
Job berkala mengecek `pending`/`review` lewat `get_status` (menangkap webhook yang hilang) dan menutup pesanan kedaluwarsa setelah dicek. Admin punya tombol "Cek status".

## Skenario wajib diuji
Signature salah; webhook ganda; urutan terbalik; nominal tidak cocok; bayar setelah kedaluwarsa; gateway timeout saat membuat tagihan; dua klik bayar; refund sebagian.
