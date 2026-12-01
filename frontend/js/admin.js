// frontend/js/admin.js
const LOGIN_PAGE_URL = "login.html";

function cekSesiKedaluwarsa() {
    const token = localStorage.getItem("campusfix_token");
    if (!token) return true;

    let expMs = Number(localStorage.getItem("campusfix_token_exp") || 0);
    try {
        const parts = token.split(".");
        if (parts.length === 3) {
            const payload = JSON.parse(atob(parts[1].replace(/-/g, "+").replace(/_/g, "/")));
            if (typeof payload.exp === "number") expMs = payload.exp * 1000;
        }
    } catch {}

    return expMs > 0 && Date.now() >= (expMs - 10000);
}

function paksaLogoutSesiHabis() {
    localStorage.removeItem("campusfix_token");
    localStorage.removeItem("campusfix_role");
    localStorage.removeItem("campusfix_token_exp");
    window.location.href = `${LOGIN_PAGE_URL}?expired=1`;
}

// Jalankan pengecekan langsung saat halaman dibuka, setiap 15 detik, dan saat tab kembali aktif
if (cekSesiKedaluwarsa()) {
    paksaLogoutSesiHabis();
}
setInterval(() => {
    if (cekSesiKedaluwarsa()) paksaLogoutSesiHabis();
}, 15000);
document.addEventListener("visibilitychange", () => {
    if (!document.hidden && cekSesiKedaluwarsa()) paksaLogoutSesiHabis();
});

const API_BASE_URL = "https://campusfix-api.ahmadnajib.eu.cc";

let semuaDataLaporan = []; 

function bukaLightboxAdmin(src) {
    if (!src) return;
    const lb = document.getElementById("lightboxFotoAdmin");
    const img = document.getElementById("imgLightboxAdmin");
    if (!lb || !img) return;

    img.src = src;
    lb.classList.remove("d-none");
    lb.classList.add("d-flex");
}

function tutupLightboxAdmin() {
    const lb = document.getElementById("lightboxFotoAdmin");
    if (!lb) return;

    lb.classList.add("d-none");
    lb.classList.remove("d-flex");
}

document.addEventListener("DOMContentLoaded", () => {

    const token = localStorage.getItem("campusfix_token");
    const role = localStorage.getItem("campusfix_role");
    
    if (!token || role !== "admin") {
        alert("Akses ditolak! Anda bukan admin.");
        window.location.href = LOGIN_PAGE_URL;
        return;
    }

    ambilSemuaLaporan();

    document.getElementById("filterStatus").addEventListener("change", filterTabelLaporan);

    const selectTindakan = document.getElementById("selectTindakan");
    const wadahAlasanTolak = document.getElementById("wadahAlasanTolak");
    const inputAlasanTolak = document.getElementById("inputAlasanTolak");

    selectTindakan.addEventListener("change", function() {
        if (this.value === "rejected") {
            wadahAlasanTolak.classList.remove("d-none");
            inputAlasanTolak.setAttribute("required", "true");
        } else {
            wadahAlasanTolak.classList.add("d-none");
            inputAlasanTolak.removeAttribute("required");
            inputAlasanTolak.value = "";
        }
    });

    document.getElementById("formProsesLaporan").addEventListener("submit", prosesPembaruanStatus);

    document.getElementById("btnLogout").addEventListener("click", () => {
        localStorage.removeItem("campusfix_token");
        localStorage.removeItem("campusfix_role");
        localStorage.removeItem("campusfix_token_exp");
        window.location.href = LOGIN_PAGE_URL;
    });

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
            const lb = document.getElementById("lightboxFotoAdmin");
            if (lb && !lb.classList.contains("d-none")) {
                e.stopPropagation();
                tutupLightboxAdmin();
            }
        }
    }, true);
});

function formatWaktuAdmin(isoString) {
    if (!isoString) return { singkat: "-", jam: "", lengkap: "-" };
    const dateObj = new Date(isoString);
    if (Number.isNaN(dateObj.getTime())) return { singkat: "-", jam: "", lengkap: "-" };

    const tanggalLengkap = dateObj.toLocaleDateString("id-ID", {
        timeZone: "Asia/Jakarta",
        weekday: "long",
        day: "numeric",
        month: "long",
        year: "numeric"
    });
    const tanggalSingkat = dateObj.toLocaleDateString("id-ID", {
        timeZone: "Asia/Jakarta",
        weekday: "short",
        day: "numeric",
        month: "short",
        year: "numeric"
    });
    const jam = dateObj.toLocaleTimeString("id-ID", {
        timeZone: "Asia/Jakarta",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false
    }).replace(/\./g, ":");

    return {
        singkat: tanggalSingkat,
        jam: `${jam} WIB`,
        lengkap: `${tanggalLengkap}, ${jam} WIB`
    };
}

// Palet Warna Status sesuai Panduan Design System SuperApp
function getStatusMeta(rawStatus) {
    const statusLower = rawStatus ? rawStatus.toLowerCase() : "pending";
    if (statusLower === "pending" || statusLower === "baru") {
        return {
            key: "pending",
            badgeStyle: "background-color: #5E6E63; color: #FFFFFF;",
            iconClass: "bi-circle-fill",
            text: "Baru",
            isFinal: false
        };
    }
    if (statusLower === "accepted") {
        return {
            key: "accepted",
            badgeStyle: "background-color: #1C5DA8; color: #FFFFFF;",
            iconClass: "bi-arrow-repeat",
            text: "Diproses",
            isFinal: false
        };
    }
    if (statusLower === "completed") {
        return {
            key: "completed",
            badgeStyle: "background-color: #1B7A43; color: #FFFFFF;",
            iconClass: "bi-check-circle-fill",
            text: "Selesai",
            isFinal: true
        };
    }
    if (statusLower === "rejected") {
        return {
            key: "rejected",
            badgeStyle: "background-color: #B3261E; color: #FFFFFF;",
            iconClass: "bi-x-circle-fill",
            text: "Ditolak",
            isFinal: true
        };
    }
    return {
        key: statusLower,
        badgeStyle: "background-color: #5E6E63; color: #FFFFFF;",
        iconClass: "bi-circle-fill",
        text: rawStatus || "Baru",
        isFinal: false
    };
}

// Resolusi URL foto
function resolvePhotoUrl(report) {
    const rawUrl = report.photo_url || report.image_url || report.photo || report.foto_url || "";
    if (!rawUrl) {
        return "https://placehold.co/400x300?text=Tidak+Ada+Foto";
    }
    if (rawUrl.startsWith("http://") || rawUrl.startsWith("https://") || rawUrl.startsWith("data:")) {
        return rawUrl;
    }
    return `${API_BASE_URL}${rawUrl.startsWith("/") ? "" : "/"}${rawUrl}`;
}

// --- AMBIL DATA ---
async function ambilSemuaLaporan() {
    const tbodyLaporan = document.getElementById("tbodyLaporan");
    const dataKosongRow = document.getElementById("dataKosongRow");
    
    tbodyLaporan.innerHTML = `
        <tr id="loadingRow">
            <td colspan="5" class="text-center py-5" style="color: #44574B;">
                <div class="spinner-border spinner-border-sm mb-2" style="color: #155E38;" role="status"></div>
                <br>Memuat data laporan...
            </td>
        </tr>
    `;
    dataKosongRow.classList.add("d-none");

    try {
        const response = await fetch(`${API_BASE_URL}/api/admin/reports`, {
            method: "GET",
            headers: {
                "Authorization": `Bearer ${localStorage.getItem("campusfix_token")}`
            }
        });

        if (response.status === 401) {
            paksaLogoutSesiHabis();
            return;
        }

        if (!response.ok) throw new Error("Gagal mengambil data laporan");

        const result = await response.json();
        semuaDataLaporan = Array.isArray(result) ? result : (result.data || result.reports || []);

        const activeFilter = document.getElementById("filterStatus").value;
        if (activeFilter === "semua") {
            renderTabel(semuaDataLaporan);
        } else {
            const filtered = semuaDataLaporan.filter(r => getStatusMeta(r.status).key === activeFilter);
            renderTabel(filtered);
        }

    } catch (error) {
        console.error("Error Fetching Admin Reports:", error);
        tbodyLaporan.innerHTML = `<tr><td colspan="5" class="text-center py-4" style="color: #B3261E;">Terjadi kesalahan saat memuat data.</td></tr>`;
    }
}

// --- FUNGSI RENDER TABEL & FILTER ---
function renderTabel(dataArray) {
    const tbodyLaporan = document.getElementById("tbodyLaporan");
    const dataKosongRow = document.getElementById("dataKosongRow");
    
    tbodyLaporan.innerHTML = "";

    if (dataArray.length === 0) {
        dataKosongRow.classList.remove("d-none");
        return;
    }

    dataKosongRow.classList.add("d-none");

    dataArray.forEach(report => {
        const statusMeta = getStatusMeta(report.status);
        const waktu = formatWaktuAdmin(report.created_at);

        const reportDataJson = encodeURIComponent(JSON.stringify(report));
        const btnClass = statusMeta.isFinal ? "btn-ds-detail" : "btn-ds-primary";
        const btnLabel = statusMeta.isFinal ? "Detail" : `Proses <i class="bi bi-arrow-right ms-1"></i>`;

        const tr = document.createElement("tr");
        tr.innerHTML = `
            <td class="px-4">
                <div class="fw-semibold" style="color: #14261B; font-size: 13px;">${waktu.singkat}</div>
                <div style="color: #44574B; font-size: 12px;">${waktu.jam}</div>
            </td>
            <td class="fw-semibold" style="color: #14261B;">${report.category || "-"}</td>
            <td class="text-truncate" style="max-width: 220px; color: #44574B; font-size: 13px;">${report.location || "-"}</td>
            <td>
                <span class="status-badge" style="${statusMeta.badgeStyle}">
                    <i class="bi ${statusMeta.iconClass}"></i> ${statusMeta.text}
                </span>
            </td>
            <td class="px-4 text-end">
                <button class="btn btn-sm ${btnClass} px-3 py-1" onclick="bukaModalProses('${reportDataJson}')">
                    ${btnLabel}
                </button>
            </td>
        `;
        tbodyLaporan.appendChild(tr);
    });
}

function filterTabelLaporan(e) {
    const keywordStatus = e.target.value; 
    
    if (keywordStatus === "semua") {
        renderTabel(semuaDataLaporan);
    } else {
        const filteredData = semuaDataLaporan.filter(report => {
            return getStatusMeta(report.status).key === keywordStatus;
        });
        renderTabel(filteredData);
    }
}

// --- FUNGSI MODAL ---
function bukaModalProses(reportDataEncoded) {
    const report = JSON.parse(decodeURIComponent(reportDataEncoded));
    const statusMeta = getStatusMeta(report.status);
    const waktuLapor = formatWaktuAdmin(report.created_at);
    const waktuUpdate = formatWaktuAdmin(report.updated_at);
    
    // Isi data ke dalam modal
    document.getElementById("modalReportId").value = report.id;
    document.getElementById("modalWaktuLapor").textContent = waktuLapor.lengkap;
    document.getElementById("modalKategori").textContent = report.category || "-";
    document.getElementById("modalLokasi").textContent = report.location || "-";
    document.getElementById("modalDeskripsi").textContent = report.description || "-";

    // Atur tampilan Waktu Diterima/Diproses, Waktu Selesai, atau Waktu Ditolak
    const wadahWaktuStatus = document.getElementById("modalWadahWaktuStatus");
    const labelWaktuStatus = document.getElementById("modalLabelWaktuStatus");
    const teksWaktuStatus = document.getElementById("modalWaktuStatus");

    if (statusMeta.key === "accepted") {
        wadahWaktuStatus.classList.remove("d-none");
        labelWaktuStatus.textContent = "Waktu Diterima & Diproses";
        teksWaktuStatus.textContent = waktuUpdate.lengkap;
    } else if (statusMeta.key === "completed") {
        wadahWaktuStatus.classList.remove("d-none");
        labelWaktuStatus.textContent = "Waktu Selesai";
        teksWaktuStatus.textContent = waktuUpdate.lengkap;
    } else if (statusMeta.key === "rejected") {
        wadahWaktuStatus.classList.remove("d-none");
        labelWaktuStatus.textContent = "Waktu Ditolak";
        teksWaktuStatus.textContent = waktuUpdate.lengkap;
    } else {
        wadahWaktuStatus.classList.add("d-none");
        teksWaktuStatus.textContent = "-";
    }

    const badgeEl = document.getElementById("modalStatusBadge");
    badgeEl.className = "status-badge";
    badgeEl.setAttribute("style", statusMeta.badgeStyle);
    badgeEl.innerHTML = `<i class="bi ${statusMeta.iconClass}"></i> ${statusMeta.text}`;

    // Tampilkan alasan penolakan jika status Ditolak
    const modalWadahAlasan = document.getElementById("modalWadahAlasanTolak");
    const modalAlasanTolak = document.getElementById("modalAlasanTolak");
    if (statusMeta.key === "rejected") {
        modalAlasanTolak.textContent = report.admin_note || "Tidak ada keterangan penolakan.";
        modalWadahAlasan.classList.remove("d-none");
    } else {
        modalWadahAlasan.classList.add("d-none");
        modalAlasanTolak.textContent = "-";
    }
    
    // Foto
    const fotoElement = document.getElementById("modalFotoLaporan");
    fotoElement.onerror = function() {
        this.onerror = null;
        this.src = "https://placehold.co/400x300?text=Gagal+Memuat+Foto";
    };
    fotoElement.src = resolvePhotoUrl(report);

    // Reset Form Modal
    const formEl = document.getElementById("formProsesLaporan");
    const selectTindakan = document.getElementById("selectTindakan");
    const infoAlurStatus = document.getElementById("infoAlurStatus");
    const kolomDetail = document.getElementById("kolomDetailLaporan");
    const kolomAksi = document.getElementById("kolomAksiAdmin");

    formEl.reset();
    document.getElementById("wadahAlasanTolak").classList.add("d-none");
    document.getElementById("inputAlasanTolak").removeAttribute("required");
    document.getElementById("alertProses").classList.add("d-none");

    // Sembunyikan kolom tindakan jika status sudah final (Selesai / Ditolak)
    if (statusMeta.isFinal) {
        kolomAksi.classList.add("d-none");
        kolomDetail.className = "col-12";
    } else {
        kolomAksi.classList.remove("d-none");
        kolomDetail.className = "col-md-6 mb-3 mb-md-0";

        const optAccepted = selectTindakan.querySelector('option[value="accepted"]');
        const optCompleted = selectTindakan.querySelector('option[value="completed"]');
        const optRejected = selectTindakan.querySelector('option[value="rejected"]');

        if (statusMeta.key === "pending") {
            optAccepted.disabled = false;
            optCompleted.disabled = true;
            optRejected.disabled = false;
            infoAlurStatus.textContent = "Laporan baru dapat diterima untuk diproses atau ditolak.";
        } else if (statusMeta.key === "accepted") {
            optAccepted.disabled = true;
            optCompleted.disabled = false;
            optRejected.disabled = true;
            infoAlurStatus.textContent = "Laporan sedang diproses. Tindakan selanjutnya adalah menandai Selesai.";
        }
    }

    // Tampilkan Modal
    const modalInstance = new bootstrap.Modal(document.getElementById('modalProsesLaporan'));
    modalInstance.show();
}

async function prosesPembaruanStatus(e) {
    e.preventDefault();
    
    const reportId = document.getElementById("modalReportId").value;
    const newStatus = document.getElementById("selectTindakan").value;
    const adminNote = document.getElementById("inputAlasanTolak").value.trim();
    const btnSimpan = document.getElementById("btnSimpanStatus");
    const alertProses = document.getElementById("alertProses");

    btnSimpan.disabled = true;
    btnSimpan.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> Menyimpan...`;
    alertProses.classList.add("d-none");

    try {
        const payload = {
            status: newStatus
        };
        
        if (newStatus === "rejected") {
            payload.admin_note = adminNote;
        }

        const response = await fetch(`${API_BASE_URL}/api/admin/reports/${reportId}/status`, {
            method: "PATCH",
            headers: {
                "Content-Type": "application/json",
                "Authorization": `Bearer ${localStorage.getItem("campusfix_token")}`
            },
            body: JSON.stringify(payload)
        });

        if (response.status === 401) {
            paksaLogoutSesiHabis();
            return;
        }

        if (response.ok) {
            if (document.activeElement) {
                document.activeElement.blur();
            }
            const modalEl = document.getElementById('modalProsesLaporan');
            const modalInstance = bootstrap.Modal.getInstance(modalEl);
            modalInstance.hide();

            ambilSemuaLaporan();
        } else {
            const errData = await response.json().catch(() => ({}));
            const errorDetail = Array.isArray(errData.detail)
                ? errData.detail.map(item => item.msg).join(", ")
                : (errData.detail || errData.message || `Gagal memperbarui status (${response.status})`);
            throw new Error(errorDetail);
        }

    } catch (error) {
        console.error("Update Status Error:", error);
        alertProses.className = "alert py-2 mb-3";
        alertProses.setAttribute("style", "background-color: #FDECEA; color: #B3261E; border: 1px solid #F5C2BE; border-radius: 10px; font-size: 13px;");
        alertProses.textContent = error.message;
        alertProses.classList.remove("d-none");
    } finally {
        btnSimpan.disabled = false;
        btnSimpan.textContent = "Simpan Perubahan";
    }
}