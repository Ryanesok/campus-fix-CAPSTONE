const { appUrl, applyContextTheme } = window.CampusFixCommon;
const { apiFetch, fetchCurrentSession, forceLogoutExpired, isRedirecting, logoutAndRedirect, scheduleIdleWarning } = window.CampusFixSession;

// Base URL Backend API (ambil dari js/config.js)
const API_BASE_URL = window.CampusFixCommon.getApiBaseUrl();
const MAX_UPLOAD_BYTES = 5 * 1024 * 1024; // 5 MB
const ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];

function extractApiError(errorData, fallbackMsg) {
    if (!errorData) return fallbackMsg;
    if (Array.isArray(errorData.detail)) {
        return errorData.detail
            .map(err => `${err.loc ? err.loc.join(".") + ": " : ""}${err.msg}`)
            .join(", ");
    }
    return errorData.detail || errorData.message || fallbackMsg;
}

document.addEventListener("DOMContentLoaded", async () => {

    // --- PENGECEKAN AUTENTIKASI (sumber kebenaran dari /api/auth/me) ---
    const me = await fetchCurrentSession(API_BASE_URL);
    if (!me) {
        if (!isRedirecting()) window.location.href = appUrl("pages/login.html");
        return;
    }

    if (me.role === "admin") {
        window.location.href = appUrl("pages/admin.html");
        return;
    }

    const authSource = me.auth_source || "local";
    if (typeof applyContextTheme === "function") {
        applyContextTheme(authSource);
    }
    if (me.session) {
        scheduleIdleWarning(me.session, authSource);
    }

    const dashboardHref = appUrl("pages/dashboard.html");
    const riwayatHref = appUrl("pages/riwayat.html");

    const navBrandIndex = document.getElementById("navBrandIndex");
    if (navBrandIndex) navBrandIndex.href = dashboardHref;
    const navDashboardIndex = document.getElementById("navDashboardIndex");
    if (navDashboardIndex) navDashboardIndex.href = dashboardHref;
    const navRiwayatIndex = document.getElementById("navRiwayatIndex");
    if (navRiwayatIndex) navRiwayatIndex.href = riwayatHref;

    // Helper untuk menangani sesi habis (401)
    function handleUnauthorized() {
        forceLogoutExpired(authSource);
    }

    // --- LOGIKA LOGOUT / KEMBALI KE MY-SUKA ---
    const btnLogout = document.getElementById("btnLogoutUtama");
    if (btnLogout) {
        if (authSource === "mysuka") {
            const portalLink = document.createElement("a");
            portalLink.href = "https://mysuka.web.id/dashboard";
            portalLink.className = "btn btn-nav-outline";
            portalLink.textContent = "Kembali ke My-SUKA";
            btnLogout.replaceWith(portalLink);
        } else {
            btnLogout.addEventListener("click", () => {
                logoutAndRedirect(API_BASE_URL);
            });
        }
    }

    // --- REFERENSI ELEMEN FORM ---
    const fotoInput = document.getElementById("fotoFasilitas");
    const previewContainer = document.getElementById("previewContainer");
    const previewImage = document.getElementById("previewImage");
    const loadingAI = document.getElementById("loadingAI");

    const kategoriContainer = document.getElementById("kategoriContainer");
    const alertSaranAI = document.getElementById("alertSaranAI");
    const teksSaranAI = document.getElementById("teksSaranAI");
    const kategoriFinal = document.getElementById("kategoriFinal");

    const detailContainer = document.getElementById("detailContainer");
    const formLaporan = document.getElementById("formLaporan");
    const btnKirim = document.getElementById("btnKirim");

    // State aplikasi
    let lastAiCategory = null;
    let currentObjectUrl = null;

    // --- LOGIKA UNGGAH FOTO & PREDIKSI AI ---
    fotoInput.addEventListener("change", async function (e) {
        const file = e.target.files[0];
        if (!file) return;

        // Validasi format & ukuran file sebelum diproses
        if (!ALLOWED_IMAGE_TYPES.includes(file.type)) {
            alert("Format foto tidak didukung. Gunakan file JPEG, PNG, atau WebP.");
            fotoInput.value = "";
            return;
        }

        if (file.size > MAX_UPLOAD_BYTES) {
            alert("Ukuran foto melebihi batas maksimum 5 MB.");
            fotoInput.value = "";
            return;
        }

        // Reset UI & state saat foto baru dipilih
        kategoriContainer.classList.add("d-none");
        detailContainer.classList.add("d-none");
        alertSaranAI.classList.add("d-none");
        kategoriFinal.value = "";
        lastAiCategory = null;

        // Tampilkan preview foto di browser
        if (currentObjectUrl) {
            URL.revokeObjectURL(currentObjectUrl);
        }
        currentObjectUrl = URL.createObjectURL(file);
        previewImage.src = currentObjectUrl;
        previewContainer.classList.remove("d-none");
        loadingAI.classList.remove("d-none");

        // Kirim foto ke backend dengan token Authorization
        try {
            const formData = new FormData();
            formData.append("photo", file);

            const response = await apiFetch(`${API_BASE_URL}/api/predictions`, {
                method: "POST",
                body: formData
            });

            if (response.status === 401) {
                handleUnauthorized();
                return;
            }

            if (!response.ok) {
                const errData = await response.json().catch(() => ({}));
                const errMsg = extractApiError(errData, `Server error (${response.status})`);
                throw new Error(errMsg);
            }

            const result = await response.json();
            const prediction = result.prediction || {};
            const rawCategory = (prediction.category || "").trim();
            const confidence = typeof prediction.confidence === "number" ? prediction.confidence : 0;
            const persen = (confidence * 100).toFixed(0);

            const displayLabelMap = {
                "AC": "AC",
                "KURSI": "Kursi",
                "LAMPU": "Lampu",
                "PROYEKTOR": "Proyektor"
            };

            const upperCategory = rawCategory.toUpperCase();
            const displayLabel = displayLabelMap[upperCategory] || "";

            if (displayLabel) {
                lastAiCategory = upperCategory;
            }

            teksSaranAI.textContent = "Saran AI: ";
            const strongLabel = document.createElement("strong");
            strongLabel.textContent = displayLabel || rawCategory || "-";
            teksSaranAI.appendChild(strongLabel);
            teksSaranAI.appendChild(document.createTextNode(` (Keyakinan: ${persen}%)`));

            if (confidence >= 0.7 && displayLabel) {
                alertSaranAI.className = "alert alert-custom alert-ds-success py-3 px-3 mb-3";
                const hasUpperOption = Boolean(kategoriFinal.querySelector(`option[value="${upperCategory}"]`));
                kategoriFinal.value = hasUpperOption ? upperCategory : displayLabel;
            } else {
                alertSaranAI.className = "alert alert-custom alert-ds-warning py-3 px-3 mb-3";
                teksSaranAI.appendChild(document.createElement("br"));
                const hintSpan = document.createElement("span");
                hintSpan.style.fontSize = "12px";
                hintSpan.style.color = "var(--ds-text-main)";
                hintSpan.textContent = "Sistem kurang yakin. Mohon periksa kembali pilihan kategori di bawah.";
                teksSaranAI.appendChild(hintSpan);
                kategoriFinal.value = "";
            }

            alertSaranAI.classList.remove("d-none");
        } catch (error) {
            console.error("Kesalahan Prediksi AI:", error);
            alertSaranAI.className = "alert alert-custom alert-ds-danger py-3 px-3 mb-3";
            teksSaranAI.textContent = `Gagal memproses gambar dengan AI (${error.message}). Silakan pilih kategori secara manual.`;
            alertSaranAI.classList.remove("d-none");
        } finally {
            loadingAI.classList.add("d-none");
            kategoriContainer.classList.remove("d-none");
            detailContainer.classList.remove("d-none");
        }
    });

    // --- LOGIKA KIRIM LAPORAN KE BACKEND ---
    formLaporan.addEventListener("submit", async function (e) {
        e.preventDefault();

        const file = fotoInput.files[0];
        const kategori = kategoriFinal.value;
        const lokasi = document.getElementById("lokasi").value.trim();
        const deskripsi = document.getElementById("deskripsi").value.trim();

        if (!file || !kategori || !lokasi || !deskripsi) {
            alert("Harap lengkapi semua kolom yang wajib diisi.");
            return;
        }

        if (lokasi.length > 255) {
            alert("Lokasi maksimal 255 karakter.");
            return;
        }

        if (deskripsi.length > 5000) {
            alert("Deskripsi kerusakan maksimal 5000 karakter.");
            return;
        }

        const formData = new FormData();
        formData.append("photo", file);
        formData.append("category", kategori.toUpperCase());
        if (lastAiCategory) {
            formData.append("ai_category", lastAiCategory);
        }
        formData.append("location", lokasi);
        formData.append("description", deskripsi);

        btnKirim.disabled = true;
        btnKirim.innerHTML = `<span class="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span> Mengirim...`;

        try {
            const response = await apiFetch(`${API_BASE_URL}/api/reports`, {
                method: "POST",
                body: formData
            });

            if (response.status === 401) {
                handleUnauthorized();
                return;
            }

            if (response.ok) {
                alert("Laporan berhasil dikirim! Terima kasih.");
                formLaporan.reset();
                lastAiCategory = null;
                if (currentObjectUrl) {
                    URL.revokeObjectURL(currentObjectUrl);
                    currentObjectUrl = null;
                }
                previewContainer.classList.add("d-none");
                kategoriContainer.classList.add("d-none");
                detailContainer.classList.add("d-none");
                alertSaranAI.classList.add("d-none");
            } else {
                const errorData = await response.json().catch(() => ({}));
                const detailMsg = extractApiError(errorData, "Laporan gagal disimpan.");
                alert(`Gagal mengirim laporan:\n${detailMsg}`);
            }
        } catch (error) {
            console.error("Error API Laporan:", error);
            alert("Terjadi kesalahan jaringan. Pastikan backend server sedang berjalan.");
        } finally {
            btnKirim.disabled = false;
            btnKirim.innerHTML = `Kirim Laporan <i class="bi bi-send ms-1"></i>`;
        }
    });
});