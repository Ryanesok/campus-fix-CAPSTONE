# My-SUKA — Kontrak SSO Final v1.1

> **Status:** Baseline kontrak integrasi  
> **Versi:** 1.1.0  
> **Tanggal:** 2 Desember 2026  
> **Identity Provider (IdP):** My-SUKA  
> **Cakupan:** SISKA, CampusFix, SukaKetemu, TERAS-SC, Box Archive, dan PaaS  
> **Domain portal:** `https://mysuka.web.id`

> **Model navigasi:** Portal-first untuk pengguna My-SUKA; local-auth tetap didukung khusus akun operasional layanan.

## Riwayat perubahan v1.1.0

- Menetapkan route portal `/`, `/login`, dan `/dashboard`.
- Menetapkan tujuan dashboard setiap microapp sebagai `/<service>/dashboard`.
- Mengganti tombol logout pada sesi SSO menjadi **Kembali ke My-SUKA** tanpa mengakhiri sesi.
- Menetapkan logout global dari dashboard portal sebagai satu-satunya logout pengguna utama.
- Menambahkan kebijakan idle timeout terpusat dan sinkronisasi aktivitas lintas microapp.
- Memperjelas bahwa tabel `service_users` bukan tabel wajib; pemetaan dapat berada pada tabel `users` yang sudah ada.
- Memisahkan konteks autentikasi SSO My-SUKA dan autentikasi lokal petugas/admin.

## 1A. Kontrak routing portal dan microapp

### Route portal utama

| Route | Fungsi | Akses |
| --- | --- | --- |
| `/` | Landing page My-SUKA | Publik |
| `/login` | Login terpusat | Pengguna belum login |
| `/dashboard` | Beranda portal, daftar layanan, profil pengguna, dan logout global | Sesi My-SUKA aktif |

Route portal tersebut merupakan route kanonis. Setelah login berhasil, pengguna diarahkan ke `/dashboard`.

### Route dashboard microapp

Setelah pengguna memilih layanan dari portal dan SSO berhasil, microapp mengarahkan pengguna ke dashboard layanan:

| Service ID | Dashboard |
| --- | --- |
| `siska` | `/siska/dashboard` |
| `campusfix` | `/campusfix/dashboard` |
| `sukaketemu` | `/sukaketemu/dashboard` |
| `terassc` | `/terassc/dashboard` |
| `archive` | `/archive/dashboard` |
| `paas` | `/paas/dashboard` |

Setiap layanan boleh memiliki route internal lain sesuai fitur masing-masing. Namun, default landing setelah callback SSO harus menuju route dashboard yang terdaftar untuk layanan tersebut, kecuali ada `return_to` internal yang telah divalidasi dan diizinkan.

### Tombol kembali untuk sesi My-SUKA

Jika sesi microapp dibuat melalui SSO My-SUKA (`auth_source=mysuka`), tombol pada dashboard layanan wajib berlabel **Kembali ke My-SUKA** dan mengarahkan pengguna ke:

```text
https://mysuka.web.id/dashboard
```

Tombol ini adalah navigasi, bukan logout. Tindakan tersebut:

- MUST NOT mengakhiri sesi My-SUKA.
- MUST NOT memanggil endpoint global logout.
- MUST NOT mencabut sesi lokal microapp hanya karena pengguna kembali ke portal.
- MUST mempertahankan kemampuan pengguna membuka layanan lain tanpa login ulang selama sesi pusat masih valid.

### Logout lokal untuk akun operasional

Jika pengguna masuk melalui autentikasi lokal layanan (`auth_source=local`), tombol **Logout/Keluar** tetap tersedia dan mengakhiri sesi lokal layanan tersebut.

Kondisi ini berlaku untuk petugas, admin, reviewer, atau akun operasional lain yang memang diizinkan oleh kebijakan layanan untuk login melalui domain aktif layanan. Keberadaan login lokal tidak boleh menjadi jalur alternatif untuk membuat akun mahasiswa/dosen/staf utama.

Microapp MUST menentukan `auth_source` di sisi backend ketika sesi dibuat dan menyimpannya sebagai bagian dari sesi server. Frontend tidak boleh menentukan atau mengubah sendiri nilai tersebut. Parameter URL, query string, atau nilai local storage tidak boleh menjadi sumber keputusan.

## 1. Tujuan dan prinsip

Dokumen ini menetapkan kontrak autentikasi bersama antara My-SUKA sebagai **Central Identity Provider (IdP)** dan enam microapp sebagai **Relying Party (RP) / Service Provider (SP)**.

Tujuan:

1. Akun pengguna utama hanya dikelola My-SUKA.
2. Microapp tidak menyediakan registrasi atau password lokal untuk pengguna utama.
3. Satu kali login My-SUKA memungkinkan akses ke enam layanan tanpa login ulang selama sesi IdP valid.
4. Setiap microapp tetap independen, mempertahankan database, fitur, data operasional, dan role internalnya.
5. Microapp membuat sesi lokal setelah identitas My-SUKA diverifikasi.
6. SISKA boleh menyediakan alur anonim yang dikelola SISKA sendiri.

Prinsip wajib:

- **My-SUKA owns identity:** autentikasi utama, status akun, direktori identitas, dan sesi pusat dikelola My-SUKA.
- **Microapp owns authorization:** role operasional, permission, assignment petugas, dan hak akses fitur dikelola layanan masing-masing.
- **No duplicate credentials:** microapp tidak menyimpan password akun My-SUKA.
- **Local session is allowed:** microapp membuat sesi lokal setelah SSO berhasil.
- **Stable subject:** `sub` adalah `users.id` My-SUKA, bukan NIM atau email.
- **Backend verification:** exchange code dan validasi token dilakukan backend, bukan JavaScript browser.

## 2. Komponen dan istilah

| Istilah | Arti |
| --- | --- |
| IdP | My-SUKA, pusat autentikasi dan penerbit identitas |
| RP / SP | Microapp yang mempercayai identitas My-SUKA |
| `sub` | Subject identifier stabil pengguna di My-SUKA |
| Authorization code | Kode sementara, sekali pakai, untuk memulai sesi layanan |
| Callback | Endpoint microapp penerima `code` dan `state` |
| Code exchange | Pertukaran authorization code melalui backend My-SUKA |
| Handoff token | JWT berumur sangat pendek untuk membuktikan identitas saat login layanan |
| Local session | Sesi aplikasi yang diterbitkan dan dikelola microapp |
| Service role | Role dan izin pengguna di satu microapp |
| Back-channel logout | Pemberitahuan logout dari server ke server |

## 3. Identitas dan sumber data

### 3.1 Direktori pengguna My-SUKA

Database Identity Provider memiliki field utama:

| Field | Tipe yang disarankan | Keterangan |
| --- | --- | --- |
| `id` | UUID | ID unik dan stabil; menjadi subject SSO |
| `nim_nip` | VARCHAR | NIM/NIP; dapat kosong sesuai jenis akun |
| `email` | VARCHAR | Email pengguna |
| `name` | VARCHAR | Nama lengkap |
| `role` | VARCHAR | Role global My-SUKA |
| `faculty` | VARCHAR | Fakultas |
| `department` | VARCHAR | Program studi/departemen |
| `status` | VARCHAR | Minimal `active` dan `inactive` |
| `photo_url` | TEXT | URL foto profil, dapat kosong |
| `is_dummy` | BOOLEAN | Penanda akun dummy |
| `created_at` | TIMESTAMPTZ | Waktu pembuatan |
| `updated_at` | TIMESTAMPTZ | Waktu perubahan |

`id` wajib unik dan tidak berubah sepanjang siklus hidup akun. NIM/NIP dan email adalah atribut, bukan identifier SSO utama.

### 3.2 Kepemilikan data

| Data | Pemilik |
| --- | --- |
| Password, autentikasi utama, status akun | My-SUKA |
| Nama, email, NIM/NIP, fakultas, departemen, foto profil | My-SUKA |
| Role global | My-SUKA |
| Role petugas/moderator/admin khusus aplikasi | Microapp terkait |
| Permission dan assignment operasional | Microapp terkait |
| Laporan, tiket, percakapan, dokumen, kelas, container, data bisnis | Microapp terkait |
| Anonymous identity dan laporan anonim | SISKA |

### 3.3 Tidak ada registrasi pengguna utama di microapp

Microapp **MUST NOT** menyediakan registrasi mandiri untuk akun mahasiswa/dosen/staf yang seharusnya berasal dari My-SUKA.

Saat pertama kali pengguna berhasil SSO, microapp boleh membuat record lokal secara otomatis melalui **Just-in-Time (JIT) provisioning**. Record tersebut adalah pemetaan identitas, bukan akun kredensial baru.

Petugas atau akun operasional khusus tetap boleh diatur melalui mekanisme internal layanan. Jika petugas juga merupakan pengguna institusi, identitas utamanya tetap berasal dari My-SUKA dan role petugas diberikan secara lokal.

## 4. Identitas layanan dan callback

Setiap microapp memiliki `client_id`, `client_secret`, dan callback URI terdaftar. Kredensial antar-layanan harus berbeda.

| Service ID | Nama | Base path | Callback relatif |
| --- | --- | --- | --- |
| `siska` | SISKA | `/siska` | `/siska/sso-callback` |
| `campusfix` | CampusFix | `/campusfix` | `/campusfix/sso-callback` |
| `sukaketemu` | SukaKetemu | `/sukaketemu` | `/sukaketemu/sso-callback` |
| `terassc` | TERAS-SC | `/terassc` | `/terassc/sso-callback` |
| `archive` | Box Archive | `/archive` | `/archive/sso-callback` |
| `paas` | PaaS | `/paas` | `/paas/sso-callback` |

Callback produksi untuk deployment satu domain:

```text
https://mysuka.web.id/siska/sso-callback
https://mysuka.web.id/campusfix/sso-callback
https://mysuka.web.id/sukaketemu/sso-callback
https://mysuka.web.id/terassc/sso-callback
https://mysuka.web.id/archive/sso-callback
https://mysuka.web.id/paas/sso-callback
```

Jika suatu layanan memakai origin terpisah (misalnya subdomain untuk isolasi keamanan), callback harus didaftarkan dengan origin tersebut. Jangan menerima callback URI arbitrer dari parameter request.

Contoh konfigurasi setiap microapp:

```dotenv
MYSUKA_ISSUER=https://mysuka.web.id
MYSUKA_CLIENT_ID=<service-specific-client-id>
MYSUKA_CLIENT_SECRET=<unique-secret-for-this-service>
MYSUKA_CALLBACK_URL=https://mysuka.web.id/<service>/sso-callback
MYSUKA_JWKS_URL=https://mysuka.web.id/.well-known/jwks.json
```

Nama environment variable boleh disesuaikan dengan stack, tetapi makna dan pemisahan rahasianya harus sama.

## 5. Protokol autentikasi

Kontrak v1 menggunakan pola **Authorization Code + PKCE (S256)** dengan pertukaran code melalui backend-to-backend. Authorization code bukan sesi dan tidak membawa data profil.

### 5.1 Urutan login

1. Pengguna membuka microapp.
2. Jika belum memiliki sesi lokal, microapp membuat `state`, `code_verifier`, dan `code_challenge` (S256).
3. Microapp menyimpan transaksi tersebut sementara secara aman dan mengikatnya ke browser.
4. Browser diarahkan ke endpoint launch My-SUKA.
5. My-SUKA memeriksa sesi IdP. Jika belum login, pengguna diarahkan ke halaman login pusat.
6. Setelah autentikasi, My-SUKA memeriksa status akun dan kelayakan akses.
7. My-SUKA menerbitkan authorization code acak, singkat, sekali pakai, dan terikat ke client serta redirect URI.
8. Browser diarahkan ke callback microapp dengan `code` dan `state`.
9. Backend microapp memvalidasi `state`, lalu menukar code ke My-SUKA melalui koneksi server-to-server.
10. Backend My-SUKA memvalidasi client, secret, code, redirect URI, expiry, status penggunaan code, dan PKCE.
11. My-SUKA mengembalikan handoff token singkat.
12. Backend microapp memverifikasi signature dan claims token.
13. Microapp mengambil atau membuat pemetaan pengguna lokal, menentukan role lokal, lalu membuat sesi lokal.
14. Browser diarahkan ke dashboard atau tujuan awal yang telah divalidasi.

### 5.2 Endpoint My-SUKA

| Method | Endpoint | Fungsi |
| --- | --- | --- |
| `GET` | `/api/sso/launch?app={service_id}` | Memulai SSO untuk layanan terdaftar |
| `POST` | `/api/sso/exchange` | Menukar authorization code dari backend microapp |
| `GET` | `/.well-known/jwks.json` | Menyediakan public signing keys |
| `POST` | `/api/sso/logout` | Mengakhiri sesi IdP / memproses permintaan logout |
| `POST` | Endpoint back-channel tiap microapp | Menerima notifikasi logout server-to-server |

Source My-SUKA yang telah dibahas sebelumnya telah memiliki konsep route launch, exchange, logout, dan JWKS. Nama path dan schema final harus konsisten di IdP dan semua client.

### 5.3 Launch

Request browser:

```http
GET /api/sso/launch?app=siska
```

Ketentuan:

- `app` harus cocok dengan `service_id` yang terdaftar.
- My-SUKA menentukan callback dari registry server-side.
- Client tidak boleh mengirim callback bebas untuk mengganti callback terdaftar.
- Request harus terikat pada transaksi client, termasuk `state` dan PKCE challenge.
- Jika pengguna belum login, My-SUKA meminta login terlebih dahulu.
- Akun `inactive` atau diblokir tidak boleh memperoleh code.
- Pengguna tidak boleh mengganti `app` untuk mendapatkan token client lain.

### 5.4 Callback

Contoh redirect:

```http
GET /siska/sso-callback?code=<one-time-code>&state=<original-state>
```

Callback microapp wajib:

- Memastikan `state` sama dengan transaksi sebelum redirect.
- Menolak state hilang, salah, kedaluwarsa, atau sudah dipakai.
- Tidak menampilkan `code` ke halaman HTML atau log.
- Tidak menukarkan code dari JavaScript browser.
- Menukar code melalui backend.
- Menghapus parameter `code` dari URL setelah proses selesai dengan redirect ke URL bersih.
- Mengarahkan pengguna hanya ke halaman internal yang tervalidasi, bukan open redirect.

### 5.5 Code exchange

Request backend microapp:

```http
POST /api/sso/exchange
Content-Type: application/json
```

```json
{
  "grant_type": "authorization_code",
  "client_id": "siska",
  "client_secret": "<service-specific-secret>",
  "code": "<one-time-authorization-code>",
  "redirect_uri": "https://mysuka.web.id/siska/sso-callback",
  "code_verifier": "<original-pkce-verifier>"
}
```

Ketentuan:

- `client_id` dan `client_secret` harus milik layanan yang sama.
- `redirect_uri` harus sama persis dengan URI terdaftar dan URI saat launch.
- `code_verifier` harus cocok dengan challenge yang tersimpan pada code.
- Code hanya dapat ditukar sekali.
- Code kedaluwarsa maksimal **30 detik**.
- Code dibuat dengan cryptographically secure random generator.
- Secret hanya dikirim backend microapp melalui HTTPS.
- Secret tidak boleh berada di frontend, bundle JavaScript, mobile app publik, atau repository.
- Error exchange tidak boleh membocorkan detail validasi secret, code, atau akun.

Contoh respons berhasil:

```json
{
  "token_type": "Bearer",
  "access_token": "<short-lived-signed-handoff-jwt>",
  "expires_in": 60
}
```

`access_token` di sini adalah **handoff token**, bukan token sesi permanen microapp dan bukan access token Firebase/Supabase. Token hanya digunakan untuk membuktikan hasil autentikasi saat callback.

### 5.6 Masa berlaku

| Artefak | Masa berlaku maksimum v1 |
| --- | ---: |
| Authorization code | 30 detik |
| Handoff JWT | 60 detik |
| Local session | Ditentukan kebijakan microapp |
| Sesi My-SUKA | Ditentukan kebijakan portal |

Jangan memperpanjang handoff token untuk menggantikan local session.

## 6. Format Handoff JWT

### 6.1 Header

```json
{
  "alg": "RS256",
  "typ": "JWT",
  "kid": "<active-key-id>"
}
```

`alg` wajib `RS256`. Client harus menolak algoritma yang tidak diizinkan, termasuk `none`.

### 6.2 Claims wajib

Contoh payload:

```json
{
  "iss": "https://mysuka.web.id",
  "aud": "siska",
  "sub": "2b9f7e8a-5e4d-4a73-a87f-6b8c0d1f1234",
  "iat": 1796227200,
  "exp": 1796227260,
  "jti": "b5a3e8f0-9d52-4a8d-8f42-5c3c7f7d9a11",
  "typ": "mysuka_sso",
  "service_id": "siska",
  "profile": {
    "nim_nip": "123456789",
    "email": "user@student.uin-suka.ac.id",
    "name": "Nama Pengguna",
    "role": "MAHASISWA",
    "faculty": "Fakultas Contoh",
    "department": "Program Studi Contoh",
    "status": "active",
    "photo_url": "https://example.invalid/profile.webp"
  }
}
```

| Claim | Wajib | Keterangan |
| --- | --- | --- |
| `iss` | Ya | Harus sama persis dengan `MYSUKA_ISSUER` |
| `aud` | Ya | Harus sama dengan client ID layanan penerima |
| `sub` | Ya | UUID `users.id` My-SUKA; identifier stabil |
| `iat` | Ya | Waktu token diterbitkan (Unix seconds) |
| `exp` | Ya | Waktu kedaluwarsa (Unix seconds) |
| `jti` | Ya | ID token unik untuk deteksi replay |
| `typ` | Ya | Harus `mysuka_sso` |
| `service_id` | Ya | ID layanan tujuan |
| `profile` | Ya | Atribut profil dasar yang diizinkan |

### 6.3 Validasi JWT

Backend microapp wajib memeriksa:

1. Signature valid dengan public key dari JWKS My-SUKA.
2. Algoritma tepat `RS256`.
3. `kid` ditemukan pada JWKS.
4. `iss` sama persis dengan issuer yang dikonfigurasi.
5. `aud` sama persis dengan `client_id` microapp.
6. `sub` tidak kosong dan sesuai UUID identitas My-SUKA.
7. `exp` belum lewat dan `iat` tidak berada jauh di masa depan.
8. `typ` bernilai `mysuka_sso`.
9. `service_id` cocok dengan layanan penerima.
10. Token belum pernah digunakan; deduplikasi `jti` wajib dilakukan bila replay store tersedia.
11. `profile.status` adalah `active`.
12. Token tidak digunakan untuk layanan lain atau sebagai sesi jangka panjang.

Toleransi clock skew maksimal yang disarankan 30 detik. Server harus memiliki sinkronisasi waktu.

### 6.4 JWKS

Endpoint:

```http
GET /.well-known/jwks.json
```

Contoh struktur (nilai key hanya ilustrasi):

```json
{
  "keys": [
    {
      "kty": "RSA",
      "use": "sig",
      "alg": "RS256",
      "kid": "mysuka-signing-key-2026-01",
      "n": "<base64url-modulus>",
      "e": "AQAB"
    }
  ]
}
```

Ketentuan:

- JWKS hanya berisi public key.
- Private signing key tidak boleh dikirim ke microapp.
- Microapp boleh cache JWKS, tetapi harus refresh jika `kid` baru ditemukan.
- Rotasi key harus mendukung masa transisi dengan menerbitkan public key lama dan baru selama token lama masih mungkin diverifikasi.
- Jika JWKS tidak dapat diverifikasi atau key tidak ditemukan setelah refresh, login gagal secara aman.

## 7. Pemetaan pengguna di microapp

Setelah handoff JWT valid, microapp wajib menemukan atau membuat pemetaan akun lokal berdasarkan `sub` My-SUKA. Proses pembuatan otomatis ini disebut **Just-in-Time (JIT) provisioning**.

**Yang wajib adalah pemetaan identitas yang unik dan dapat divalidasi, bukan nama tabel tertentu.** Tabel `service_users` di bawah hanya salah satu pola implementasi dan tidak wajib dibuat jika tabel `users` yang sudah ada dapat menyimpan hubungan tersebut.

### 7.1 Pola A — gunakan tabel `users` yang sudah ada (direkomendasikan bila cocok)

Jika microapp sudah memiliki tabel `users`, dan satu row dapat merepresentasikan satu akun pengguna layanan, tambahkan kolom pemetaan yang diperlukan. Contoh konseptual:

```sql
ALTER TABLE users
    ADD COLUMN mysuka_user_id UUID,
    ADD COLUMN auth_source VARCHAR(30) NOT NULL DEFAULT 'local';

CREATE UNIQUE INDEX users_mysuka_user_id_unique
    ON users (mysuka_user_id)
    WHERE mysuka_user_id IS NOT NULL;
```

Ketentuan:

- `mysuka_user_id` menyimpan claim `sub`, yaitu UUID `users.id` dari My-SUKA.
- Untuk akun lokal yang tidak berasal dari My-SUKA, `mysuka_user_id` boleh `NULL`.
- `auth_source` ditetapkan backend, misalnya `mysuka` atau `local`.
- Jangan menambahkan `password_hash` untuk akun SSO hanya demi meniru login lokal.
- Jika tabel sudah memiliki kolom atau relasi ekuivalen, gunakan yang ada; hindari kolom duplikat.
- Terapkan migrasi sesuai database dan pola schema yang digunakan aplikasi. Contoh SQL di atas bukan migrasi universal untuk semua stack.

### 7.2 Pola B — tabel `service_users` terpisah

Gunakan tabel relasi terpisah jika tabel `users` tidak cocok diubah, memiliki struktur kompleks, atau aplikasi memang memisahkan identitas eksternal dari profil akun lokal.

Contoh:

```sql
CREATE TABLE service_users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE
        REFERENCES users(id) ON DELETE CASCADE,
    mysuka_user_id UUID NOT NULL UNIQUE,
    local_role VARCHAR(80),
    status VARCHAR(30) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

Dalam pola ini:

- `user_id` adalah foreign key ke akun lokal pada tabel `users`.
- `mysuka_user_id` menyimpan UUID `sub` dari My-SUKA.
- `local_role` dan `status` adalah atribut pemetaan/otorisasi lokal sesuai kebijakan aplikasi.
- `mysuka_user_id` bukan foreign key lintas database ke Identity My-SUKA. Database microapp tetap independen.

Skema awal yang hanya berisi `id`, `mysuka_user_id`, `local_role`, dan `status` tidak memiliki hubungan eksplisit ke row `users`. Karena itu, jika tabel tersebut dimaksudkan sebagai tabel pemetaan ke akun lokal, tambahkan `user_id` atau definisikan dengan jelas bahwa `id` memang merupakan ID akun lokal yang sama. Jangan membuat dua identitas lokal yang tidak terhubung.

### 7.3 Invarian pemetaan yang wajib

Apa pun pola tabelnya:

1. Satu `mysuka_user_id` hanya boleh dipetakan ke satu akun pengguna utama pada satu microapp.
2. Pemetaan dibuat atau diperbarui hanya setelah code exchange dan validasi token berhasil.
3. `sub` adalah identifier utama; jangan menggunakan email, NIM, atau NIP sebagai pengganti `sub`.
4. Microapp tidak menyimpan password My-SUKA.
5. `local_role` ditentukan oleh kebijakan layanan, bukan disalin begitu saja dari role global.
6. Akun lokal yang sudah ada hanya boleh di-link melalui aturan rekonsiliasi yang aman dan dapat diaudit. Jangan menggabungkan akun otomatis hanya berdasarkan email/NIM tanpa verifikasi kepemilikan dan keunikan.
7. Jika ada lebih dari satu akun lokal yang cocok, hentikan linking otomatis dan minta rekonsiliasi admin.
8. Status akun lokal tetap dapat menolak akses meskipun akun pusat aktif.
9. Profil dasar dari My-SUKA dapat disimpan sebagai snapshot minimal untuk kebutuhan UI, tetapi My-SUKA tetap sumber kebenaran atribut institusi.
10. Data bisnis lama dan foreign key operasional harus tetap dipertahankan selama migrasi.

### 7.4 Role global dan lokal

Contoh:

- My-SUKA mengirim `role = MAHASISWA`.
- SISKA dapat memetakan ke role lokal `PELAPOR`.
- CampusFix dapat memetakan ke role lokal `USER`.
- Citra yang merupakan staf institusi dapat memiliki role global `STAF`, tetapi diberi role `PETUGAS` di SISKA melalui administrasi SISKA.
- Role `ADMIN`, `PETUGAS`, `REVIEWER`, atau role operasional lainnya ditetapkan dan diaudit oleh microapp terkait.

Jangan menyamakan role global dan role lokal antar-microapp.

## 8. Sesi lokal, konteks autentikasi, dan profil dashboard

Setelah SSO berhasil:

1. Microapp membuat sesi lokal sendiri.
2. Browser menerima cookie sesi melalui respons backend.
3. Cookie produksi wajib `HttpOnly` dan `Secure`.
4. `SameSite` dipilih sesuai arsitektur origin dan diuji pada alur callback.
5. Cookie menggunakan `Path` sesempit mungkin, tetapi `Path` bukan batas keamanan antar-aplikasi.
6. Sesi memiliki expiry, rotasi, dan mekanisme revoke.
7. Handoff JWT tidak disimpan sebagai pengganti sesi lokal.
8. Backend menyimpan konteks autentikasi sesi, minimal `auth_source=mysuka` untuk sesi SSO atau `auth_source=local` untuk sesi lokal.

`auth_source` ditetapkan berdasarkan jalur autentikasi yang berhasil dan tidak boleh dipercaya dari input browser. Bila satu aplikasi memiliki beberapa jenis akun lokal, simpan juga identitas jenis akun/realm sesuai model otorisasi aplikasi.

### 8.1 Profil dashboard

Dashboard microapp yang diakses melalui My-SUKA menampilkan informasi profil pengguna yang bersumber dari identitas pusat, misalnya:

- Foto profil (jika tersedia).
- Nama.
- NIM/NIP (jika tersedia).
- Role lokal pada layanan tersebut.

Profil boleh menggunakan snapshot lokal minimal. Perubahan profil dapat disinkronkan saat SSO berikutnya atau melalui mekanisme profile update yang diautentikasi.

### 8.2 Tombol navigasi sesuai sumber autentikasi

| `auth_source` pada sesi server | Tombol di dashboard | Perilaku |
| --- | --- | --- |
| `mysuka` | **Kembali ke My-SUKA** | Navigasi ke `https://mysuka.web.id/dashboard`; tidak menghapus sesi apa pun |
| `local` | **Logout/Keluar** | Mengakhiri sesi lokal microapp |

Untuk sesi `mysuka`, tombol kembali tidak boleh memanggil local logout maupun global logout. Sesi lokal layanan boleh tetap ada sampai expiry, revoke, atau global logout. Saat pengguna membuka layanan itu kembali, layanan dapat menggunakan sesi lokal yang masih valid, tetapi tetap wajib menghormati status sesi pusat melalui mekanisme validasi/revokasi yang ditetapkan pada Bagian 9.

Untuk sesi `local`, logout hanya mengakhiri sesi lokal tersebut dan tidak boleh mengakhiri sesi My-SUKA atau sesi layanan lain.

## 9. Logout, idle timeout, dan sinkronisasi sesi

Terdapat tiga perilaku yang berbeda:

1. **Kembali ke My-SUKA:** navigasi dari microapp ke portal tanpa logout.
2. **Local logout:** mengakhiri sesi lokal petugas/admin atau akun lokal pada satu microapp.
3. **Global logout:** logout dari dashboard portal yang mengakhiri sesi My-SUKA dan mencabut sesi microapp terkait.

### 9.1 Kembali ke portal

Tombol **Kembali ke My-SUKA** pada sesi `auth_source=mysuka` mengarahkan browser ke:

```text
https://mysuka.web.id/dashboard
```

Tindakan ini tidak memanggil endpoint logout, tidak menghapus cookie portal, dan tidak mencabut sesi lokal. Tujuannya agar pengguna dapat memilih microapp lain tanpa autentikasi ulang selama sesi My-SUKA masih aktif.

### 9.2 Local logout

Untuk sesi `auth_source=local`:

1. Microapp mencabut sesi lokal pada server.
2. Cookie lokal dihapus dengan atribut yang sama seperti saat dibuat.
3. Pengguna diarahkan ke halaman publik atau login lokal layanan sesuai kebijakan layanan.
4. Logout lokal tidak mengklaim sesi My-SUKA atau layanan lain sudah berakhir.

Untuk sesi `auth_source=mysuka`, UI dashboard tidak menampilkan tombol logout lokal sebagai tindakan utama; gunakan **Kembali ke My-SUKA**. Jika layanan menyediakan opsi khusus untuk mengakhiri sesi layanan saja, opsi itu harus diberi label yang jelas, tidak disamakan dengan logout portal, dan tidak boleh menghapus sesi pusat.

### 9.3 Global logout dari portal

Untuk pengguna utama, tombol **Logout/Keluar** tersedia pada `https://mysuka.web.id/dashboard`. Ketika dipilih:

1. My-SUKA mengakhiri sesi IdP pusat dan mencatat event logout.
2. My-SUKA mengirim back-channel logout ke seluruh microapp yang memiliki sesi terkait pengguna tersebut.
3. Setiap microapp memvalidasi event dan mencabut sesi lokal SSO terkait `sub` (dan session identifier jika kontrak implementasi menggunakannya).
4. My-SUKA menghapus cookie sesi pusat.
5. Browser diarahkan ke `/login` atau `/`.

Logout portal harus idempotent. Kegagalan sementara pada satu microapp tidak boleh membuat sesi pusat tetap aktif. My-SUKA mencatat status pengiriman/retry dan menampilkan hasil yang tidak menyesatkan; sesi pusat tetap diakhiri. Microapp yang belum menerima event harus tetap memvalidasi status pusat atau menolak sesi ketika masa validasinya habis.

### 9.4 Back-channel logout

My-SUKA mengirim notifikasi server-to-server ke endpoint back-channel masing-masing microapp. Payload ditandatangani dan minimal mencakup:

```json
{
  "iss": "https://mysuka.web.id",
  "aud": "siska",
  "sub": "2b9f7e8a-5e4d-4a73-a87f-6b8c0d1f1234",
  "iat": 1796227300,
  "exp": 1796227360,
  "jti": "unique-logout-event-id",
  "typ": "mysuka_backchannel_logout"
}
```

Implementasi produksi sebaiknya juga menyertakan identifier sesi pusat (`sid`) agar hanya sesi yang berkaitan yang dicabut, bukan semua sesi pengguna pada perangkat lain, kecuali kebijakan memang menghendaki logout semua sesi. Event harus diverifikasi signature, issuer, audience, expiry, type, dan `jti`, diproses idempotent, serta diautentikasi server-to-server.

Jika suatu microapp belum memiliki endpoint back-channel, catat sebagai gap dan jangan menyatakan global logout end-to-end sudah terpenuhi.

### 9.5 Idle timeout terpusat

Auto logout berlaku untuk sesi pengguna yang berasal dari My-SUKA (`auth_source=mysuka`). Sesi lokal petugas/admin mengikuti kebijakan idle timeout masing-masing microapp dan tidak otomatis terikat pada sesi My-SUKA.

Kebijakan awal yang direkomendasikan dan dapat dikonfigurasi:

| Parameter | Nilai awal |
| --- | ---: |
| Idle timeout | 30 menit tanpa aktivitas |
| Peringatan sebelum berakhir | 2 menit |
| Absolute session lifetime | 8 jam sejak autentikasi, walaupun aktif |
| Pemeriksaan status sesi pusat oleh microapp | Maksimal setiap 1–5 menit atau pada operasi sensitif |
| Masa toleransi sinkronisasi logout | Tidak boleh melebihi interval validasi yang disepakati |

Kebijakan final dapat diubah oleh pengelola My-SUKA, tetapi semua layanan harus mengikuti nilai yang sama untuk sesi SSO.

### 9.6 Definisi aktivitas dan pembaruan idle timer

- Aktivitas bermakna mencakup interaksi pengguna yang terautentikasi dengan aplikasi, misalnya navigasi, aksi UI, atau request API yang sah.
- Polling otomatis, heartbeat latar belakang, refresh token otomatis, telemetry, dan request sistem tidak boleh dianggap aktivitas manusia; jika tidak, sesi dapat terus hidup tanpa interaksi pengguna.
- Aktivitas dari microapp mana pun yang berasal dari sesi My-SUKA harus memperbarui waktu aktivitas pusat melalui mekanisme backend yang terautentikasi.
- Microapp tidak boleh memperbarui idle timer hanya berdasarkan timestamp yang dikirim bebas oleh browser.
- Jika portal dan microapp berada pada origin berbeda, gunakan endpoint aktivitas server-to-server yang terautentikasi atau mekanisme session activity yang disepakati; jangan mengandalkan akses cookie lintas origin.
- Jika tidak ada aktivitas bermakna sampai idle timeout, My-SUKA menandai sesi pusat kedaluwarsa dan memulai global logout.
- Setelah idle timeout, pengguna harus login kembali melalui `/login`.

### 9.7 Peringatan dan penanganan sesi kedaluwarsa

Sebelum idle timeout, UI dapat menampilkan peringatan bahwa sesi akan berakhir dalam dua menit. Interaksi pengguna yang sah dapat memperbarui aktivitas dan menutup peringatan jika sesi masih valid.

Jika sesi pusat kedaluwarsa saat pengguna sedang berada di microapp:

1. Microapp menghentikan akses ke fitur yang memerlukan autentikasi.
2. Microapp mencabut sesi lokal SSO saat menerima logout event atau saat validasi pusat menyatakan sesi tidak aktif.
3. Pengguna diarahkan ke halaman login My-SUKA atau halaman informasi sesi berakhir.
4. Jangan mengubah sesi tersebut menjadi sesi lokal atau anonymous secara otomatis.
5. Fitur anonymous SISKA tetap mengikuti alur anonymous SISKA yang terpisah.

## 10. Anonymous user SISKA

SISKA memiliki dua jalur identitas:

**Pengguna terautentikasi**

- Login menggunakan SSO My-SUKA.
- `sub` My-SUKA menjadi referensi identitas.
- SISKA membuat sesi lokal dan menetapkan role/permission internal.

**Pengguna anonim**

- Alur anonim dibuat dan dikelola SISKA.
- Anonymous user tidak harus memiliki akun My-SUKA.
- Identitas anonim tidak boleh otomatis ditautkan ke profil My-SUKA.
- Data pelapor anonim, metadata, log, notifikasi, dan akses petugas harus dirancang agar tidak membocorkan identitas pelapor.
- SSO tidak boleh membatalkan jaminan anonimitas fitur SISKA.

**Peringatan isolasi:** path `/siska` pada origin yang sama bukan isolasi keamanan yang kuat. Karena SISKA menangani data sensitif, evaluasi origin/subdomain terpisah, cookie scope, CSP, storage, service worker, CORS, dan logging. Jika tetap satu origin, lakukan threat-model dan kontrol tambahan; cookie `Path` bukan security boundary.

## 11. Kebijakan per layanan

| Service | Identitas utama | Tanggung jawab lokal |
| --- | --- | --- |
| SISKA | My-SUKA SSO | Pelapor terautentikasi, anonymous user, petugas, reviewer, kasus, privasi laporan |
| CampusFix | My-SUKA SSO | Pelapor, petugas fasilitas, assignment, tiket, status perbaikan |
| SukaKetemu | My-SUKA SSO | Profil operasional, unggahan, klaim barang, OTP, moderasi |
| TERAS-SC | My-SUKA SSO | Peserta, petugas, admin, data operasional TERAS-SC |
| Box Archive | My-SUKA SSO | Keanggotaan kelas, dosen/pengelola, dokumen, arsip, akses data |
| PaaS | My-SUKA SSO | Student/instructor/admin, kuota, container, sandbox, audit aktivitas |

Tabel ini menetapkan batas tanggung jawab, bukan memaksakan nama role atau skema database yang sama pada semua layanan.

## 12. Keamanan minimum

Seluruh implementasi produksi wajib:

- Menggunakan HTTPS.
- Menggunakan Authorization Code + PKCE (S256).
- Membuat code sekali pakai, maksimal 30 detik.
- Membuat handoff token maksimal 60 detik.
- Menggunakan `client_secret` unik per microapp dan menyimpannya server-side.
- Memvalidasi JWT RS256: issuer, audience, expiry, type, service ID, dan key ID.
- Mempublikasikan hanya public key pada JWKS.
- Memvalidasi `state` acak, terikat transaksi, sekali pakai.
- Menggunakan redirect URI exact-match dan allowlist.
- Menggunakan cookie sesi `HttpOnly`, `Secure`, dan `SameSite` yang tepat.
- Melindungi endpoint berbasis cookie dari CSRF.
- Menerapkan rate limiting pada login, launch, exchange, dan endpoint sensitif.
- Mencatat audit autentikasi tanpa password, secret, authorization code, atau token mentah.
- Memeriksa status akun di IdP.
- Tidak membocorkan keberadaan akun atau detail secret melalui error.
- Menyinkronkan waktu server.
- Mendokumentasikan rotasi key dan secret.
- Menggunakan CORS allowlist; jangan wildcard bersama credentials.
- Tidak menggunakan token dari query string sebagai sesi permanen.
- Tidak menggunakan satu `client_secret` untuk enam layanan.

### 12.1 Minimalisasi data

Klaim profil dibatasi pada atribut yang diperlukan. Jika layanan tidak membutuhkan fakultas, departemen, atau foto, jangan menggunakannya tanpa alasan. Hindari menyalin seluruh direktori pengguna ke database microapp.

## 13. Error contract

Format JSON:

```json
{
  "error": "invalid_grant",
  "error_description": "Authorization code is invalid or expired."
}
```

| HTTP | `error` | Makna |
| ---: | --- | --- |
| 400 | `invalid_request` | Parameter wajib hilang atau format salah |
| 400 | `invalid_grant` | Code salah, kedaluwarsa, sudah digunakan, atau PKCE gagal |
| 401 | `invalid_client` | Kredensial client tidak valid |
| 403 | `access_denied` | Akun tidak aktif atau tidak diizinkan |
| 404 | `unknown_service` | Service ID tidak terdaftar |
| 429 | `rate_limited` | Terlalu banyak request |
| 500 | `server_error` | Kesalahan internal |

`error_description` harus aman dan tidak mengandung stack trace, SQL, secret, atau detail verifikasi internal.

## 14. Registry layanan

My-SUKA menyimpan registry di server-side, bukan mengambil daftar client dari parameter browser.

Contoh konseptual:

```yaml
services:
  siska:
    name: SISKA
    enabled: true
    callback_url: https://mysuka.web.id/siska/sso-callback
    client_secret_env: SSO_CLIENT_SECRET_SISKA
  campusfix:
    name: CampusFix
    enabled: true
    callback_url: https://mysuka.web.id/campusfix/sso-callback
    client_secret_env: SSO_CLIENT_SECRET_CAMPUSFIX
  sukaketemu:
    name: SukaKetemu
    enabled: true
    callback_url: https://mysuka.web.id/sukaketemu/sso-callback
    client_secret_env: SSO_CLIENT_SECRET_SUKAKETEMU
  terassc:
    name: TERAS-SC
    enabled: true
    callback_url: https://mysuka.web.id/terassc/sso-callback
    client_secret_env: SSO_CLIENT_SECRET_TERASSC
  archive:
    name: Box Archive
    enabled: true
    callback_url: https://mysuka.web.id/archive/sso-callback
    client_secret_env: SSO_CLIENT_SECRET_ARCHIVE
  paas:
    name: PaaS
    enabled: true
    callback_url: https://mysuka.web.id/paas/sso-callback
    client_secret_env: SSO_CLIENT_SECRET_PAAS
```

Ini bentuk konseptual; sesuaikan dengan format konfigurasi portal-api. Nilai secret tidak ditulis di YAML atau Git, hanya direferensikan melalui secret manager/environment.

## 15. Kewajiban implementasi

### 15.1 My-SUKA (IdP)

- Menjadi satu-satunya IdP untuk akun pengguna utama.
- Menyimpan direktori identitas sumber kebenaran.
- Mengelola service registry, callback allowlist, dan client credential.
- Menyediakan launch, exchange, JWKS, dan mekanisme logout.
- Menerbitkan code dan token sesuai expiry.
- Menolak akun tidak aktif.
- Mendukung rotasi signing key.
- Menyediakan credential berbeda per layanan.
- Tidak mengelola role operasional internal microapp.

### 15.2 Setiap microapp (RP/SP)

- Menonaktifkan registrasi akun utama dan login password lokal untuk pengguna institusi setelah migrasi tervalidasi.
- Memiliki callback dan backend exchange.
- Memiliki client ID dan secret unik.
- Memvalidasi token secara lengkap.
- Membuat sesi lokal yang aman dan mencatat `auth_source` di sisi backend.
- Melakukan JIT provisioning berdasarkan `sub`; memakai tabel `users` yang ada atau tabel pemetaan terpisah.
- Menjaga role, permission, dan data operasional lokal.
- Menampilkan profil dari identitas My-SUKA.
- Menampilkan tombol **Kembali ke My-SUKA** untuk sesi SSO dan mengarahkannya ke `/dashboard` tanpa logout.
- Mempertahankan logout lokal untuk akun petugas/admin yang login lokal.
- Mendukung back-channel logout dan validasi status sesi pusat.
- Melaporkan aktivitas bermakna agar idle timeout lintas layanan konsisten.
- Mempertahankan data lama melalui linking terkontrol.
- Menjaga fitur khusus, termasuk anonymous user SISKA.

## 16. Checklist penerimaan

Integrasi satu microapp memenuhi kontrak v1 jika seluruh tes berikut lulus:

- [ ] Pengguna tanpa sesi lokal diarahkan ke My-SUKA.
- [ ] Pengguna belum login diminta login di My-SUKA.
- [ ] Pengguna yang sudah login dapat kembali tanpa login ulang.
- [ ] Callback hanya menerima transaksi dengan `state` valid.
- [ ] Authorization code hanya dapat digunakan sekali.
- [ ] Authorization code kedaluwarsa maksimal 30 detik.
- [ ] PKCE S256 diverifikasi.
- [ ] Client ID/secret layanan lain ditolak.
- [ ] Redirect URI yang tidak terdaftar ditolak.
- [ ] JWT dengan signature salah ditolak.
- [ ] JWT dengan issuer/audience/service ID salah ditolak.
- [ ] JWT kedaluwarsa atau `typ` salah ditolak.
- [ ] Akun My-SUKA nonaktif ditolak.
- [ ] Pengguna pertama kali dibuatkan pemetaan lokal otomatis.
- [ ] Login berikutnya menggunakan pemetaan yang sama.
- [ ] Role lokal tidak tertimpa role global.
- [ ] Password My-SUKA tidak tersimpan di database microapp.
- [ ] Dashboard menampilkan profil pengguna yang benar.
- [ ] Setelah SSO berhasil, pengguna diarahkan ke `/<service>/dashboard`.
- [ ] Tombol pada sesi SSO berlabel **Kembali ke My-SUKA** dan menuju `/dashboard`.
- [ ] Tombol kembali tidak menghapus sesi My-SUKA maupun sesi lokal microapp.
- [ ] Dashboard portal `/dashboard` menyediakan logout global.
- [ ] Logout global mencabut sesi SSO microapp melalui back-channel atau validasi sesi pusat.
- [ ] Akun petugas/admin yang login lokal tetap memiliki tombol logout lokal.
- [ ] `auth_source` ditetapkan backend dan tidak dapat dimanipulasi frontend.
- [ ] Pemetaan `mysuka_user_id` unik; implementasi boleh menggunakan tabel `users` atau tabel relasi terpisah.
- [ ] Aktivitas bermakna dari microapp memperbarui idle timer pusat secara terautentikasi.
- [ ] Polling/heartbeat otomatis tidak menjaga sesi tetap hidup tanpa interaksi pengguna.
- [ ] Idle timeout dan absolute session lifetime diuji dari portal maupun setiap microapp.
- [ ] Sesi pusat yang kedaluwarsa menyebabkan sesi SSO lokal dicabut atau ditolak.
- [ ] Local logout mengakhiri sesi layanan.
- [ ] Back-channel logout mencabut sesi terkait secara idempotent.
- [ ] Log tidak membocorkan code, token, atau secret.
- [ ] Data bisnis lama tetap utuh.
- [ ] Fitur anonim SISKA tetap berjalan tanpa akun My-SUKA.

## 17. Tahapan rollout

Jangan aktifkan enam layanan sekaligus:

1. **IdP foundation:** pastikan registry, client credentials, code, PKCE, exchange, JWT, JWKS, dan logout stabil.
2. **Pilot satu layanan:** pilih satu microapp berisiko rendah dan jalankan acceptance checklist.
3. **SISKA:** integrasikan authenticated user sambil memastikan anonymous user tetap terpisah.
4. **Layanan berikutnya:** integrasikan CampusFix, SukaKetemu, TERAS-SC, Archive, dan PaaS satu per satu.
5. **Migrasi akun lokal:** linking data lama dan penonaktifan login lokal hanya setelah rekonsiliasi dan uji pemulihan.
6. **Global logout:** aktifkan setelah seluruh layanan memiliki endpoint back-channel yang teruji.
7. **Production enforcement:** cabut jalur login lokal pengguna utama setelah semua acceptance criteria terpenuhi.

## 18. Keputusan final v1

1. My-SUKA adalah satu-satunya IdP untuk akun pengguna utama.
2. Enam microapp tidak menyediakan registrasi mandiri untuk akun utama.
3. SSO menggunakan authorization code + PKCE dan backend exchange.
4. `sub` adalah `users.id` My-SUKA yang stabil.
5. Microapp membuat sesi lokal, bukan menggunakan handoff token sebagai sesi.
6. Microapp tetap memiliki database dan role operasional masing-masing.
7. Petugas/admin layanan dikelola layanan terkait; identitas institusinya tetap dapat berasal dari My-SUKA.
8. Anonymous user SISKA tetap menjadi mekanisme SISKA.
9. Setiap layanan memiliki client credential berbeda.
10. Path berbeda pada satu origin bukan security boundary antar-microapp.
11. Route portal kanonis adalah `/`, `/login`, dan `/dashboard`; dashboard layanan adalah `/<service>/dashboard`.
12. Tombol **Kembali ke My-SUKA** hanya navigasi dan tidak melakukan logout.
13. Logout pengguna utama dilakukan dari dashboard portal dan menjalankan global logout.
14. Sesi SSO memiliki idle timeout terpusat; aktivitas bermakna dari semua microapp disinkronkan ke My-SUKA.
15. Tabel `service_users` tidak wajib; yang wajib adalah pemetaan `sub` yang unik dan aman, baik di tabel `users` maupun tabel relasi.
16. Logout lokal tetap tersedia untuk akun operasional yang autentikasinya memang lokal.

## Lampiran A — Ringkasan alur

```text
Browser             Microapp Backend             My-SUKA IdP
   |                        |                          |
   |-- open service ------->|                          |
   |                        | create state + PKCE       |
   |<-- redirect to launch ----------------------------|
   |---------------- GET /api/sso/launch?app=... ----->|
   |<--------------- login page (if needed) -----------|
   |---------------- credentials --------------------->|
   |<--------------- redirect callback + code --------|
   |-- GET /sso-callback?code&state -->|               |
   |                                  | validate state |
   |                                  |-- POST exchange ->|
   |                                  |   client auth     |
   |                                  |   code + verifier |
   |                                  |<-- handoff JWT ---|
   |                                  | verify JWT/JWKS   |
   |                                  | map local user    |
   |                                  | create session   |
   |<-- redirect to dashboard --------|                 |
```

## Lampiran B — Catatan kompatibilitas source My-SUKA

Source/dokumentasi My-SUKA yang telah dibahas sebelumnya memuat konsep route `GET /api/sso/launch`, `POST /api/sso/exchange`, `GET /.well-known/jwks.json`, dan `POST /api/sso/logout`, handoff JWT RS256, serta kit integrasi Node/Python.

Sebelum menyatakan implementasi **conformant** terhadap dokumen final ini, verifikasi source-to-contract untuk memastikan:

- schema request/response aktual sama dengan kontrak;
- `state` dan PKCE benar-benar disimpan serta diverifikasi;
- callback URI exact-match;
- seluruh claims JWT tersedia dan divalidasi;
- replay protection authorization code dan `jti`;
- back-channel logout benar-benar diimplementasikan di IdP dan client;
- semua enam client terdaftar dengan secret berbeda.

Jika source yang berjalan berbeda dari dokumen ini, jangan menganggap fitur sudah aktif hanya karena tercantum di kontrak. Implementasikan dan uji gap tersebut sebelum production enforcement.

---

## Lampiran C — Contoh alur navigasi dan logout

### Pengguna utama: login portal, berpindah layanan, kembali

```text
Browser                 My-SUKA Portal                Microapp
   |                           |                          |
   |-- GET / ----------------->|                          |
   |-- GET /login ------------>|                          |
   |<-- login berhasil --------|                          |
   |-- GET /dashboard -------->|                          |
   |-- pilih SISKA ----------->|                          |
   |<-- SSO launch/callback flow ------------------------>|
   |                           |                   create local session
   |<-------------------------- redirect /siska/dashboard |
   |-- klik "Kembali ke My-SUKA" ------------------------>|
   |-- GET /dashboard -------->|                          |
   |                           |   sesi pusat tetap aktif |
   |-- pilih CampusFix ------->|                          |
   |<-------------------------- SSO tanpa login ulang ----|
```

### Pengguna utama: global logout

```text
Browser                 My-SUKA Portal                Microapp
   |                           |                          |
   |-- GET /dashboard -------->|                          |
   |-- klik Logout ----------->|                          |
   |                           |-- revoke IdP session     |
   |                           |-- back-channel logout -->|
   |                           |                    revoke SSO session
   |<-- redirect /login -------|                          |
```

### Akun lokal petugas/admin

```text
Browser                                      Microapp
   |                                             |
   |-- buka domain aktif layanan -------------->|
   |-- login lokal ---------------------------->|
   |<-- dashboard layanan ----------------------|
   |-- klik Logout ---------------------------->|
   |<-- sesi lokal diakhiri --------------------|
```

**Akhir dokumen — My-SUKA SSO Contract v1.1.0**
