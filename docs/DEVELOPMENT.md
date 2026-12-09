# Panduan Pengembangan

1. Siapkan Python 3.12 dan buat virtual environment di `backend/`.
2. `pip install -r requirements.txt`, salin `.env.example` ke `.env`.
3. Pastikan `DATABASE_URL` menunjuk ke database Supabase yang benar.
4. Jalankan migration dengan `python -m alembic upgrade head`.
5. Jalankan `uvicorn app.main:app --reload`.
6. Jalankan `pytest` sebelum membuat pull request.
7. Perubahan skema database selalu lewat Alembic.

## Running the migration test

The PostgreSQL migration test is opt-in and requires a fresh, disposable local
database. Start the local PostgreSQL service, then create a database whose name
contains `test`, for example:

```powershell
createdb -h 127.0.0.1 -U postgres campusfix_test
$env:MIGRATION_TEST_DATABASE_URL = "postgresql+psycopg://postgres@127.0.0.1:5432/campusfix_test"
.venv\Scripts\python.exe -m pytest backend\tests\test_migrations_postgres.py -q
```

The test refuses non-local hosts and database names without `test`. It supplies
minimal `auth` and `storage` stubs and the `authenticated` role so the unchanged
migrations 001–007 can run on plain PostgreSQL; it checks the 005-to-head
upgrade, downgrade to 005, and re-upgrade while verifying the email backfill,
review deduplication, indexes, retry timestamp, and report photo paths. The
test compares RLS policy definitions across revisions, but the stubs do not
verify Supabase authorization or Storage behavior. Without
`MIGRATION_TEST_DATABASE_URL`, pytest skips this test.

## Supabase setelah setup awal

Migration kedua mengaktifkan RLS, policy Storage, dan trigger profile otomatis.
Pastikan bucket `report-photos` sudah dibuat sebagai bucket private dengan MIME
`image/jpeg`, `image/png`, dan `image/webp`, serta batas 5 MB.
Endpoint pembuatan laporan menggunakan `SUPABASE_SERVICE_ROLE_KEY` hanya di
backend untuk menyimpan foto ke bucket private. Jangan pernah memasukkan key ini
ke frontend atau commit ke repository.

Untuk membuat admin pertama:

1. Buat user melalui Authentication > Users atau alur sign-up aplikasi.
2. Salin UUID user tersebut.
3. Jalankan SQL berikut di Supabase SQL Editor:

```sql
update public.profiles
set role = 'admin'
where id = '<UUID_USER_ADMIN>';
```

Jangan memberi role admin berdasarkan input dari frontend. Perubahan role hanya
boleh dilakukan oleh anggota tim yang berwenang melalui database/dashboard.

## Menjalankan frontend terintegrasi

Dengan backend tetap berjalan pada port `8000`, buka terminal kedua:

```powershell
Set-Location G:\project\Web\campus-fix-CAPSTONE\frontend
python -m http.server 5500
```

Buka `http://127.0.0.1:5500`. Jalankan migration terbaru dengan
`python -m alembic upgrade head` agar kolom `reports.admin_note` tersedia.
