# Kontrak API

Dokumentasi interaktif: `/docs` saat backend berjalan.

## Endpoint

| Method | Path | Keterangan |
|---|---|---|
| GET | `/health` | Cek status layanan |
| POST | `/api/auth/login` | Login dengan email dan password |
| POST | `/api/auth/register` | Registrasi pelapor; dinonaktifkan secara default (`410 Gone`) |
| GET | `/api/auth/me` | Memvalidasi token dan mengembalikan user aktif |
| POST | `/api/predictions` | Prediksi kategori dari satu foto |
| POST | `/api/reports` | Pelapor mengirim laporan |
| GET | `/api/reports/me` | Pelapor melihat riwayat laporan sendiri |
| GET | `/api/admin/reports` | Admin melihat semua laporan |
| PATCH | `/api/admin/reports/{id}/status` | Admin memperbarui status laporan |

## Autentikasi

Endpoint yang membutuhkan autentikasi menerima header:

```text
Authorization: Bearer <access-token>
```

Login dan registrasi mengembalikan response yang dipakai frontend:

```json
{
  "token": "access-token",
  "user": {
    "id": "uuid-user",
    "role": "reporter"
  }
}
```

Login lokal hanya tersedia untuk email yang tercantum di `LOCAL_LOGIN_ALLOWED_EMAILS`.
Jika allowlist kosong, semua login lokal ditolak. Registrasi publik dinonaktifkan
secara default; aktifkan `DISABLE_PUBLIC_REGISTER=false` hanya jika memang diperlukan.

Role selalu dibaca dari `public.profiles`, bukan dari input frontend.
Role `admin` hanya dapat diberikan melalui database atau dashboard Supabase.

## Prediksi

Input menggunakan `multipart/form-data` dengan field `photo` (JPEG, PNG, atau
WebP, maksimal `MAX_UPLOAD_MB`).

```json
{ "success": true, "prediction": { "category": "AC", "confidence": 0.92 } }
```

## Laporan

Input `POST /api/reports` menggunakan `multipart/form-data`:

- `photo`: satu JPEG/PNG/WebP, maksimal `MAX_UPLOAD_MB`;
- `location`: lokasi manual, maksimal 255 karakter;
- `description`: deskripsi kerusakan, maksimal 5000 karakter;
- `category`: `AC`, `KURSI`, `LAMPU`, `PROYEKTOR`, atau `LAINNYA`;
- `ai_category`: opsional, hasil prediksi model.

Backend memetakan `category` dari frontend ke kolom database
`final_category`. Response memiliki field `category`, `photo_url`,
`admin_note`, `status`, dan metadata laporan.

Status yang digunakan API:

```text
pending, accepted, rejected, completed
```

Transisi yang diperbolehkan:

```text
pending -> accepted
pending -> rejected
accepted -> completed
```

Transisi lain menghasilkan `409 Conflict`.

Untuk transisi ke `rejected`, `admin_note` wajib berisi alasan non-kosong dengan
maksimal 1000 karakter. Catatan yang mengandung tag HTML ditolak dengan status
`422 Unprocessable Entity`. Jika `admin_note` kosong pada transisi selain penolakan,
catatan yang sudah tersimpan tetap dipertahankan.

## SSO My-SUKA

Endpoint berikut dipakai portal My-SUKA dan browser pengguna. Semuanya diawali
`/campusfix` dan hanya aktif jika `SSO_ENABLED=true`.

| Method | Path | Keterangan |
|---|---|---|
| GET | `/campusfix/sso-start` | Memulai login My-SUKA (alias `/campusfix/sso/login`; keduanya dipertahankan) |
| GET | `/campusfix/sso-callback` | Callback otorisasi; memeriksa state, menukar code, lalu membuat sesi |
| POST | `/campusfix/api/backchannel-logout` | Logout back-channel (alias `/campusfix/sso/backchannel-logout`; keduanya dipertahankan) |
| GET | `/campusfix/api/widget/summary` | Ringkasan laporan untuk widget portal |

### Back-channel logout

Body: `{"logout_token": "<jwt>"}`. Token ditandatangani RS256 dan diverifikasi
dengan JWKS My-SUKA. Respons `200` berisi jumlah sesi yang dicabut; pengiriman
ulang `jti` yang sama bersifat idempoten. Token tidak valid menghasilkan `401`.
Perilaku jika token memuat `sid` dan sesi lokal memiliki `sid` NULL masih
menunggu konfirmasi My-SUKA.

### Widget summary

Header: `Authorization: Bearer <widget-jwt>`. Token harus RS256 dengan `kid` yang
dikenal, `iss` dan `aud` sesuai konfigurasi, `service_id=campusfix`,
`typ=mysuka_widget`, `sub` berupa UUID, `profile.status=active`, dan
`exp - iat <= 60` detik. Token ini tidak memerlukan `jti`, tidak dicatat untuk
replay, dan dapat dipakai ulang sampai `exp`.

```json
{
  "status": "success",
  "data": {
    "summary_title": "Laporan Saya",
    "active_count": 2,
    "count_label": "Laporan Aktif",
    "recent_items": [
      {
        "id": "uuid-laporan",
        "title": "AC - Ruang A",
        "subtitle": "pending",
        "updated_at": "2026-12-08T10:00:00Z"
      }
    ],
    "action_url": "/campusfix/dashboard"
  }
}
```

- `active_count` = jumlah laporan berstatus `pending` dan `accepted`.
- `recent_items` maksimal 10 laporan terbaru milik pengguna dengan `mysuka_user_id` = `sub`.
- Pengguna yang tidak dikenal atau tidak aktif secara lokal mendapat `active_count` 0 dan `recent_items` kosong.
- Token hilang atau tidak valid: `401`. SSO nonaktif: `503`.
- Respons memakai `Cache-Control: no-store`.

### Pemeriksaan status dan aktivitas

- Status sesi pusat (`MYSUKA_STATUS_URL`): HTTP `429` dan `5xx` dianggap tidak terjangkau, sehingga masa toleransi (`SESSION_CENTRAL_GRACE_SECONDS`) berlaku. `active=false` dan respons non-200 lainnya mencabut sesi.
- Aktivitas (`MYSUKA_ACTIVITY_URL`): payload hanya `client_id`, `client_secret`, `sid`, `sub`; dikirim paling banyak sekali per menit per `sid` (throttle di dalam proses, per worker); sesi tanpa `sid` dilewati.

Kontrak status, aktivitas, dan back-channel belum diverifikasi end-to-end dengan My-SUKA.
