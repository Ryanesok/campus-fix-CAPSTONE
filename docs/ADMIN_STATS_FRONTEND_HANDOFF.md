# Handoff Frontend: Statistik Dashboard Admin

Dokumen ini untuk tim frontend. Backend menyediakan satu endpoint statistik bulanan untuk dashboard admin. Status: **sudah dibangun** di backend (termasuk `ai_match`). Bentuk respons di bawah adalah kontrak yang berlaku; jika ada perubahan, dokumen ini akan diperbarui. Catatan: endpoint belum diuji terhadap data Supabase asli.

Rencana backend lengkap: `docs/ADMIN_STATS_PLAN.md`.

## Endpoint

```
GET /api/admin/stats/summary?month=YYYY-MM
Authorization: Bearer <token admin>
```

- Hanya untuk **admin**. Tanpa token -> `401`, token pelapor -> `403`.
- `month` opsional, format `YYYY-MM` (contoh `2026-12`). Jika tidak dikirim, backend memakai bulan berjalan menurut zona waktu **Asia/Jakarta (WIB)**.
- `month` tidak valid atau bulan di masa depan -> `422`.
- Pola pemanggilan sama seperti `admin.js` lainnya (`API_BASE_URL` + header `Authorization`). Jika `401`, panggil logout seperti pemanggilan lain.

## Arti data

- **Properti rusak** = laporan yang sudah **diterima admin**. Di backend ini berarti status `accepted` **dan** `completed` (laporan yang sudah selesai diperbaiki dulunya juga diterima). Laporan `pending` dan `rejected` **tidak dihitung**.
- Bulan sebuah laporan ditentukan oleh **tanggal laporan dibuat** (`created_at`, WIB).
- Status yang dipakai adalah status **saat ini**, jadi angka bulan lalu bisa sedikit berubah jika laporan lama baru diterima.

## Contoh respons

```json
{
  "period": {
    "month": "2026-12",
    "start": "2026-12-01",
    "end": "2026-12-31",
    "timezone": "Asia/Jakarta",
    "is_current_month": true
  },
  "totals": {
    "broken": 18,
    "in_progress": 11,
    "completed": 7,
    "previous_month": 12,
    "change_percent": 50.0
  },
  "by_category": [
    {"category": "AC", "count": 7},
    {"category": "KURSI", "count": 4},
    {"category": "LAMPU", "count": 5},
    {"category": "PROYEKTOR", "count": 2},
    {"category": "LAINNYA", "count": 0}
  ],
  "daily_trend": [
    {"date": "2026-12-01", "count": 0},
    {"date": "2026-12-02", "count": 3}
  ],
  "ai_match": null
}
```

## Penjelasan field

| Field | Keterangan |
| --- | --- |
| `period` | Bulan yang dihitung. `start` dan `end` berupa tanggal WIB (`YYYY-MM-DD`). |
| `totals.broken` | Total properti rusak bulan ini (`in_progress` + `completed`). |
| `totals.in_progress` | Sudah diterima, belum selesai. |
| `totals.completed` | Sudah selesai diperbaiki. |
| `totals.previous_month` | Total properti rusak bulan sebelumnya. |
| `totals.change_percent` | Perubahan dibanding bulan lalu dalam persen. Bisa **negatif**. **`null`** jika bulan lalu 0. |
| `by_category` | Selalu 5 kategori dengan urutan tetap: AC, KURSI, LAMPU, PROYEKTOR, LAINNYA. Kategori tanpa data tetap muncul dengan `count: 0`. Nilai kategori huruf besar. |
| `daily_trend` | Satu entri per hari, hari tanpa laporan bernilai `0`. Pada **bulan berjalan** daftar berhenti di hari ini (tidak ada hari mendatang). Bulan lalu berisi semua hari. |
| `ai_match` | Seberapa sering kategori saran AI sama dengan kategori final pelapor. Bentuk: `{"checked": 20, "matched": 17, "percent": 85.0}`. Dihitung dari **semua laporan bulan itu yang punya kategori AI, apa pun statusnya** (bukan hanya yang diterima). **`null`** jika tidak ada laporan berkategori AI bulan itu. |

## Saran tampilan

- **Kartu ringkasan:** `broken`, `in_progress`, `completed`, dan panah naik/turun dari `change_percent`.
- **Grafik batang atau donat:** `by_category` (properti apa yang paling sering rusak).
- **Grafik garis atau batang harian:** `daily_trend` (tren bulan ini).
- **Pemilih bulan (opsional):** kirim `?month=YYYY-MM`. Boleh ditunda jika belum dibutuhkan.
- **Kartu akurasi AI:** tampilkan hanya jika `ai_match` bukan `null`. Beri catatan kecil: laporan yang dikategorikan pelapor sebagai "Lainnya" selalu dihitung tidak cocok, karena AI hanya mengenal 4 kategori, sehingga persentase bisa sedikit lebih rendah.

## Kasus tepi yang harus ditangani

1. **Bulan kosong:** semua hitungan `0`, `change_percent` `null`. Tampilkan pesan "Belum ada data", jangan error.
2. **`change_percent` null:** tampilkan "-" atau "Baru", jangan "NaN%".
3. **`ai_match` null:** sembunyikan kartunya.
4. **Pemakaian label:** `LAINNYA` sebaiknya ditampilkan sebagai "Lainnya", sama seperti label kategori yang sudah ada.
5. **Tanggal:** `date` adalah tanggal WIB murni (`YYYY-MM-DD`). Jangan di-parse sebagai waktu UTC lewat `new Date("2026-12-01")` lalu `toLocaleDateString`, karena bisa bergeser sehari. Pisahkan string-nya atau gunakan label apa adanya.
6. **Library grafik:** repo ini memakai Bootstrap dan JS biasa. Chart.js lewat CDN cukup. Itu keputusan tim frontend.

## Yang tidak berubah

Tidak ada perubahan pada endpoint yang sudah ada, dan tidak ada migrasi database atau variabel konfigurasi baru.

## Catatan

- Dokumen ini ditulis sebelum endpoint dibangun, lalu diperbarui setelah selesai. Backend akan memberi tahu jika bentuk respons berubah.
- Bagian yang masih menunggu keputusan: apakah pemilih bulan dibutuhkan (endpoint sudah mendukung `?month=`).
