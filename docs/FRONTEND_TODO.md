# Catatan untuk Tim Frontend

Perubahan backend terbaru membutuhkan penyesuaian kecil di frontend. Backend sudah selesai; bagian ini dikerjakan oleh tim frontend.

## 1. WAJIB: kirim token pada endpoint prediksi AI

Endpoint `POST /api/predictions` (dan alias `/api/ai/predict`) sekarang **wajib login**. Tanpa header `Authorization`, backend membalas **401** dan saran AI di halaman unggah tidak akan muncul.

File: `frontend/js/app.js` (sekitar baris 133, pemanggilan `fetch` ke `/api/predictions`). Variabel `token` sudah tersedia di scope tersebut.

```js
const response = await fetch(`${API_BASE_URL}/api/predictions`, {
    method: "POST",
    headers: { "Authorization": `Bearer ${token}` },
    body: formData
});
```

Catatan:

- Jangan set `Content-Type` secara manual. Browser harus menambahkan boundary multipart untuk `FormData`.
- Disarankan: tangani 401 seperti pemanggilan lain agar sesi yang habis otomatis logout:

  ```js
  if (response.status === 401) { handleUnauthorized(); return; }
  ```

  letakkan sebelum pengecekan `!response.ok`.

## 2. WAJIB sebelum deploy: `API_BASE_URL`

Nilai `const API_BASE_URL = "http://127.0.0.1:8000";` masih hardcode di:

- `frontend/js/app.js`
- `frontend/js/admin.js`
- `frontend/js/login.js`
- `frontend/js/riwayat.js`

Ubah ke URL backend produksi (HTTPS). Disarankan memindahkannya ke satu file konfigurasi bersama agar cukup mengubah satu tempat. Setelah itu, minta tim backend/deploy menambahkan URL frontend ke `CORS_ORIGINS`.

## 3. Perubahan respons error (tidak perlu ubah kode, cukup diuji)

- Gambar rusak atau berdimensi terlalu besar pada `/api/predictions` kini membalas **422** (sebelumnya 500).
- Login/registrasi saat Supabase tidak terjangkau membalas **503** dengan teks umum di `message` dan `detail`.
- Gagal menyimpan laporan membalas **500** dengan `detail` "Laporan gagal disimpan."

Pastikan UI menampilkan pesan error yang wajar untuk semua status non-OK di atas.

## 4. Uji manual setelah perubahan

1. Login sebagai pelapor, unggah foto, pastikan saran AI muncul.
2. Kirim laporan dan cek halaman riwayat.
3. Login sebagai admin, ubah status laporan (pending -> accepted -> completed).
4. Hapus token di localStorage lalu unggah foto; pastikan diarahkan ke login.
