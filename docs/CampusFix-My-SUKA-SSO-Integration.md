# CampusFix — Instruksi Integrasi My-SUKA SSO v1.1.0

> **Service ID:** `campusfix`  
> **Base path:** `/campusfix`  
> **Callback:** `https://mysuka.web.id/campusfix/sso-callback`  
> **Dashboard:** `https://mysuka.web.id/campusfix/dashboard`  
> **Stack yang diketahui:** Python 3.12, FastAPI, SQLAlchemy/Alembic, Supabase PostgreSQL/Storage, Bootstrap/HTML/CSS/JS.

## 0. Konteks CampusFix yang harus dipertahankan

CampusFix memiliki backend FastAPI, database PostgreSQL melalui Supabase, SQLAlchemy/Alembic, Supabase Storage, dan frontend web. Jangan mengganti Supabase Auth/PostgreSQL/Storage atau struktur tiket hanya karena menambahkan SSO. Audit dahulu apakah Supabase Auth dipakai sebagai session/auth provider atau hanya database/storage.

My-SUKA handoff JWT **bukan** Supabase access token. Jangan mengirimkannya ke Supabase seolah-olah JWT Supabase atau mengganti signing secret Supabase dengan signing key My-SUKA.

## 1. Area implementasi khusus

Audit:

- FastAPI app/router, dependency auth, middleware, exception handler.
- Model SQLAlchemy dan migrasi Alembic untuk user/profile, role, staff, reporter, ticket, assignment.
- Supabase Auth usage (jika ada), RLS policies, service-role key, Storage access.
- Frontend route, login form, dashboard, profile menu, API client, CORS dan cookie.
- Domain deployment saat ini dan apakah reverse proxy dapat meneruskan `/campusfix`.

Semua validasi handoff JWT, code exchange, JIT provisioning, dan back-channel harus di FastAPI backend. Jangan letakkan `MYSUKA_CLIENT_SECRET` di HTML/JavaScript.

## 2. Pemetaan user dan Supabase

Gunakan tabel user existing jika sesuai; jika perlu tambahkan `mysuka_user_id` nullable unique dan `auth_source`. Jika model user tidak cocok, gunakan tabel mapping yang memiliki FK ke row user lokal.

Jika CampusFix memakai Supabase Auth:

- Jangan menganggap `sub` My-SUKA sama dengan `auth.users.id`.
- Jangan membuat sesi Supabase dengan mempercayai handoff JWT.
- Pilih setelah audit apakah CampusFix menggunakan server-side app session sendiri atau bridge terkontrol ke Supabase Auth.
- RLS harus tetap ditegakkan. Jika memakai service-role key di backend, semua authorization harus diperiksa backend dan key tidak boleh dikirim ke browser.
- Migrasi user lama harus mempertahankan relasi ticket, assignment, attachment, dan audit history.

Role lokal seperti `USER`, `PETUGAS_FASILITAS`, `ADMIN` dan permission assignment tetap dikelola CampusFix. Jangan memberikan petugas hanya karena My-SUKA role adalah `STAF`.

## 3. Routing dan UI

- Callback: `/campusfix/sso-callback`.
- Dashboard SSO: `/campusfix/dashboard`.
- Tombol sesi SSO: **Kembali ke My-SUKA** → `https://mysuka.web.id/dashboard`, tanpa logout.
- Sesi login lokal petugas/admin yang tetap diizinkan: tombol **Logout/Keluar** tetap mengakhiri sesi lokal.
- Periksa route frontend/backend agar prefix `/campusfix` konsisten di reverse proxy, FastAPI `root_path` (jika digunakan), static assets, API URL, redirect, dan cookie.
- Jangan menganggap domain deployment lama otomatis mendukung path baru. Verifikasi reverse proxy dan deployment target.

## 4. Logout dan idle

FastAPI harus menyediakan back-channel logout endpoint, misalnya route internal yang didaftarkan sebagai callback logout. Nama final endpoint ditetapkan bersama IdP; jangan mengasumsikan path yang belum disepakati. Validasi signed logout event `iss`, `aud=campusfix`, `exp`, `typ`, `jti`; revoke sesi SSO berdasarkan `sub`/`sid`, idempotent.

Implementasikan validasi status pusat maksimal 1–5 menit atau pada operasi sensitif. Aktivitas tiket yang benar-benar dilakukan pengguna dapat memperbarui idle timer pusat melalui backend terautentikasi. Polling status tiket, notifikasi background, dan telemetry tidak dihitung aktivitas manusia.

## 5. Data dan otorisasi

- Tiket, kategori, lokasi, lampiran, assignment, status perbaikan, komentar, dan audit history tetap milik CampusFix.
- My-SUKA hanya menjadi sumber identitas utama dan profil institusi.
- Status akun CampusFix dapat menolak akses walaupun akun My-SUKA aktif.
- Jangan menghapus akun atau tiket existing saat linking; lakukan rekonsiliasi akun duplikat.
- Pastikan RLS/authorization tidak dilewati oleh endpoint baru.

## 6. Tujuan dan batas perubahan

Implementasikan integrasi sesuai **My-SUKA SSO Contract v1.1.0**. My-SUKA adalah satu-satunya Identity Provider untuk akun pengguna utama (mahasiswa, dosen, dan staf). Microapp tetap menjadi pemilik database, data bisnis, role operasional, permission, dan sesi lokalnya.

**Jangan mengganti atau menghapus fitur bisnis yang sudah berjalan hanya demi integrasi SSO.** Pertahankan schema, relasi, data existing, alur operasional, dan integrasi eksternal. Lakukan migrasi aditif dan kompatibel sejauh mungkin.

## 7. Identitas dan konfigurasi SSO

Daftarkan service berikut di My-SUKA:

- `client_id`: `campusfix`
- `issuer`: `https://mysuka.web.id`
- `JWKS`: `https://mysuka.web.id/.well-known/jwks.json`
- `callback`: `https://mysuka.web.id/campusfix/sso-callback`
- Dashboard setelah callback: `/campusfix/dashboard`
- Back-channel logout: endpoint backend yang ditetapkan dan didaftarkan saat integrasi.

Environment variable konseptual (nama boleh disesuaikan dengan stack):

```dotenv
MYSUKA_ISSUER=https://mysuka.web.id
MYSUKA_CLIENT_ID=campusfix
MYSUKA_CLIENT_SECRET=<secret-unik-layanan>
MYSUKA_CALLBACK_URL=https://mysuka.web.id/campusfix/sso-callback
MYSUKA_JWKS_URL=https://mysuka.web.id/.well-known/jwks.json
MYSUKA_DASHBOARD_URL=/campusfix/dashboard
```

Secret harus unik untuk layanan ini, disimpan hanya di backend/server secret store, tidak boleh berada di frontend, Git, image publik, atau log. Jangan gunakan secret milik microapp lain.

## 8. Alur login yang wajib

1. Pengguna memilih layanan dari `https://mysuka.web.id/dashboard`.
2. Microapp memulai Authorization Code + PKCE (S256), membuat `state` acak, `code_verifier`, dan `code_challenge`.
3. Simpan transaksi sementara di server/cache dengan ikatan ke browser dan expiry pendek.
4. Arahkan browser ke launch My-SUKA untuk service ID terdaftar.
5. My-SUKA mengautentikasi pengguna dan mengembalikan browser ke callback dengan `code` dan `state`.
6. Backend memvalidasi `state`, lalu menukar code ke `POST /api/sso/exchange` melalui HTTPS server-to-server.
7. Kirim `grant_type=authorization_code`, client ID/secret, code, redirect URI exact-match, dan original `code_verifier`.
8. Verifikasi handoff JWT RS256 dengan JWKS: `iss`, `aud`, `sub`, `iat`, `exp`, `jti`, `typ=mysuka_sso`, `service_id`, dan `profile.status=active`.
9. Terapkan deduplikasi/replay protection `jti`; jangan menerima token yang salah audience/issuer/service.
10. Temukan atau buat akun lokal secara JIT berdasarkan `sub`; tentukan role lokal menggunakan aturan aplikasi.
11. Buat sesi lokal server-side dan tandai `auth_source=mysuka`.
12. Redirect ke `/campusfix/dashboard`, bersihkan query `code` dari URL.

Authorization code maksimal 30 detik dan sekali pakai. Handoff JWT maksimal 60 detik dan hanya untuk proses callback; bukan sesi permanen, bukan token Firebase/Supabase, dan tidak boleh disimpan sebagai kredensial jangka panjang.

## 9. Pemetaan identitas lokal: bukan kewajiban membuat tabel baru

Setiap akun yang berasal dari My-SUKA wajib memiliki pemetaan unik ke `sub` (UUID `users.id` My-SUKA). **Nama tabel tidak diwajibkan.**

Pilih salah satu:

- Tambahkan `mysuka_user_id` unik dan nullable pada tabel `users` yang sudah ada (nullable untuk akun lokal), serta `auth_source` bila sesuai.
- Gunakan tabel relasi khusus jika tabel `users` tidak cocok diubah. Jika memakai tabel `service_users`, hubungkan ke akun lokal dengan `user_id` foreign key dan beri unique constraint pada `mysuka_user_id`.

Jangan membuat tabel `service_users` kedua yang tidak terhubung ke akun lokal. Jangan menganggap `service_users.id` otomatis adalah ID row `users` kecuali memang desainnya demikian dan didokumentasikan.

Ketentuan:

- `sub` adalah kunci pemetaan; jangan gunakan email/NIM/NIP sebagai identifier pengganti.
- Satu `mysuka_user_id` hanya boleh terhubung ke satu akun utama pada microapp.
- Jangan menyimpan password My-SUKA.
- Jangan auto-link akun existing hanya karena email/NIM cocok. Buat proses rekonsiliasi aman dan audit-able; konflik/multi-match harus ditolak untuk ditinjau admin.
- Role global My-SUKA bukan role lokal. Role petugas/admin/reviewer/permission tetap dikelola aplikasi.
- Jangan menghapus akun existing atau merusak foreign key/data bisnis.

## 10. Sesi, profil, dan tombol dashboard

Sesi lokal dibuat oleh backend microapp. Cookie produksi harus `HttpOnly`, `Secure`, dan `SameSite` yang sesuai; sesi harus memiliki expiry, rotasi, dan revoke. Simpan `auth_source` pada sesi server-side, bukan dari query string/localStorage/frontend.

Untuk sesi `auth_source=mysuka`:

- Tampilkan profil yang relevan dari My-SUKA (nama, foto, NIM/NIP bila diperlukan) dan role lokal.
- Tombol utama di dashboard wajib **Kembali ke My-SUKA**.
- Tombol mengarah ke `https://mysuka.web.id/dashboard`.
- Tombol ini hanya navigasi: tidak memanggil logout, tidak menghapus cookie portal, tidak mencabut sesi lokal microapp, dan tidak mengakhiri sesi layanan.
- Default callback harus menuju `/campusfix/dashboard`.

Untuk sesi `auth_source=local`:

- Tombol **Logout/Keluar** tetap ada untuk akun operasional yang memang diizinkan login lokal.
- Logout lokal hanya mencabut sesi lokal ini, bukan sesi My-SUKA atau layanan lain.
- Login lokal tidak boleh menjadi jalan alternatif bagi mahasiswa/dosen/staf untuk melewati IdP.

Backend yang menentukan `auth_source`; frontend tidak boleh mengubahnya.

## 11. Global logout dan idle timeout

Logout pengguna utama dilakukan dari `https://mysuka.web.id/dashboard`. My-SUKA mengakhiri sesi pusat dan mengirim back-channel logout ke microapp. Microapp wajib menyediakan endpoint server-to-server untuk menerima event logout, memverifikasi signature, `iss`, `aud`, `exp`, `typ`, `jti`, dan memproses event secara idempotent. Cabut sesi SSO yang sesuai (`sub` dan sebaiknya `sid` bila tersedia).

Jangan mengandalkan back-channel saja. Microapp juga harus memvalidasi status sesi pusat pada interval maksimal 1–5 menit atau pada operasi sensitif, sesuai mekanisme yang disepakati. Jika sesi pusat tidak aktif/kedaluwarsa, tolak akses dan cabut sesi lokal SSO.

Kebijakan awal:

- Idle timeout: 30 menit tanpa aktivitas manusia yang bermakna.
- Peringatan: 2 menit sebelum berakhir.
- Absolute lifetime: 8 jam.
- Aktivitas bermakna dari microapp harus memperbarui aktivitas pusat melalui mekanisme backend terautentikasi.
- Polling, heartbeat otomatis, telemetry, background refresh, dan request sistem tidak boleh memperpanjang idle timer.
- Sesi lokal petugas/admin tidak otomatis mengikuti idle timeout My-SUKA; gunakan kebijakan lokal.

Jangan menganggap menghapus cookie portal otomatis menghapus cookie sesi microapp. Jangan menganggap navigasi **Kembali ke My-SUKA** sebagai logout.

## 12. Keamanan dan privasi

- HTTPS wajib.
- Exact-match callback allowlist; tidak menerima redirect arbitrer/open redirect.
- `state` terikat transaksi, sekali pakai, dan diverifikasi.
- PKCE S256 wajib.
- Client secret hanya backend.
- JWT RS256 wajib diverifikasi; refresh JWKS bila `kid` tidak ditemukan.
- Jangan log code, token, secret, password, atau data sensitif.
- Rate limit endpoint login/callback/exchange/logout dan endpoint sensitif.
- Lindungi endpoint berbasis cookie dari CSRF.
- CORS allowlist, bukan wildcard dengan credentials.
- Minimalkan atribut profil yang disimpan.
- Sinkronkan waktu server.
- Path `/service` pada satu origin bukan security boundary. Cookie Path bukan isolasi JavaScript. Evaluasi origin/subdomain, CSP, storage, service worker, CORS, dan logging sesuai sensitivitas data.

## 13. Pekerjaan implementasi

Sebelum coding:

1. Audit alur login existing, tabel user, session store, routing/base path, middleware auth, dan role.
2. Identifikasi akun pengguna utama versus akun operasional lokal.
3. Catat semua endpoint, route, middleware, migrasi, dan komponen UI yang akan disentuh.
4. Buat migration plan aditif dan strategi rollback.
5. Jangan mengubah data bisnis atau fitur yang tidak terkait.

Saat coding:

1. Implementasikan SSO callback/exchange di backend.
2. Implementasikan verifikasi JWT dan JIT mapping.
3. Implementasikan local session dan `auth_source`.
4. Implementasikan route dashboard serta tombol kembali/logout sesuai sumber autentikasi.
5. Implementasikan back-channel logout, session status validation, dan aktivitas idle terautentikasi.
6. Tambahkan audit log aman dan test.
7. Perbarui dokumentasi konfigurasi dan deployment.

## 14. Acceptance checklist

- [ ] Pengguna utama tidak bisa membuat akun/password lokal di microapp.
- [ ] Login My-SUKA yang valid menghasilkan sesi lokal microapp.
- [ ] Login pertama membuat mapping satu kali; login berikutnya memakai akun lokal yang sama.
- [ ] Mapping memakai `sub`, bukan email/NIM/NIP.
- [ ] Tidak ada password My-SUKA disimpan di microapp.
- [ ] `state`, PKCE, exact callback, RS256, `iss`, `aud`, `exp`, `typ`, `service_id`, dan `jti` diuji.
- [ ] Callback sukses berakhir di `/campusfix/dashboard`.
- [ ] Dashboard sesi SSO menampilkan profil dan tombol **Kembali ke My-SUKA**.
- [ ] Tombol kembali menuju `/dashboard` dan sesi tetap aktif.
- [ ] Akun lokal petugas/admin tetap bisa logout lokal sesuai kebijakan.
- [ ] Global logout dari portal mencabut sesi SSO microapp.
- [ ] Idle timeout 30 menit, warning 2 menit, absolute lifetime 8 jam diuji.
- [ ] Aktivitas pengguna di microapp memperbarui idle pusat; polling tidak.
- [ ] Sesi lokal tidak bisa dipakai setelah status pusat revoked/expired.
- [ ] Data existing, role lokal, relasi, dan fitur bisnis tetap berfungsi.
- [ ] Tidak ada secret/token di frontend, Git, atau log.
- [ ] Dokumentasi deployment, env, migration, rollback, dan hasil test diperbarui.

## 15. Output yang harus diserahkan developer

1. Ringkasan audit implementasi existing.
2. Daftar file yang diubah dan alasan perubahan.
3. Migration database dan rollback plan.
4. Environment variable baru (tanpa nilai secret).
5. Endpoint callback, back-channel logout, dan session validation.
6. Test unit/integration/e2e untuk acceptance checklist.
7. Instruksi deployment dan verifikasi.
8. Daftar gap yang belum selesai; jangan menyatakan SSO/global logout siap jika back-channel atau session validation belum bekerja end-to-end.

## 16. Skenario uji CampusFix khusus

- [ ] Login SSO menghasilkan sesi FastAPI/CampusFix yang tervalidasi.
- [ ] My-SUKA JWT tidak diperlakukan sebagai Supabase JWT.
- [ ] Tiket dan assignment lama tetap terhubung ke akun lokal yang benar.
- [ ] Mahasiswa/dosen tidak memperoleh role petugas/admin secara otomatis.
- [ ] RLS dan pemeriksaan authorization tetap berlaku.
- [ ] Prefix `/campusfix` benar untuk frontend, API, asset, callback, dan redirect.
- [ ] Back-channel revoke menghentikan request ticket API dari sesi yang sudah logout.
