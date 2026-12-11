const API_BASE_URL = window.CampusFixCommon.getApiBaseUrl();
const { escapeHtml, resolveSafePhotoUrl, appUrl, applyContextTheme } = window.CampusFixCommon;
const { apiFetch, fetchCurrentSession, forceLogoutExpired, isRedirecting, scheduleIdleWarning } = window.CampusFixSession;

let currentAuthSource = "local";

document.addEventListener("DOMContentLoaded", async () => {
    const me = await fetchCurrentSession(API_BASE_URL);
    if (!me) {
        if (!isRedirecting()) window.location.href = appUrl("pages/login.html");
        return;
    }

    if (me.role === "admin") {
        window.location.href = appUrl("pages/admin.html");
        return;
    }

    currentAuthSource = me.auth_source || "local";
    if (typeof applyContextTheme === "function") {
        applyContextTheme(currentAuthSource);
    }
    if (me.session) {
        scheduleIdleWarning(me.session, currentAuthSource);
    }

    const dashboardHref = appUrl("pages/dashboard.html");
    const indexHref = appUrl("index.html");

    const navBrandRiwayat = document.getElementById("navBrandRiwayat");
    if (navBrandRiwayat) navBrandRiwayat.href = dashboardHref;
    const navDashboardRiwayat = document.getElementById("navDashboardRiwayat");
    if (navDashboardRiwayat) navDashboardRiwayat.href = dashboardHref;
    const navLaporanBaru = document.getElementById("navLaporanBaru");
    if (navLaporanBaru) navLaporanBaru.href = indexHref;
    const emptyLaporanBaru = document.getElementById("emptyLaporanBaru");
    if (emptyLaporanBaru) emptyLaporanBaru.href = indexHref;

    const navActions = document.getElementById("riwayatNavActions");
    if (navActions && currentAuthSource === "mysuka") {
        const portalLink = document.createElement("a");
        portalLink.href = "https://mysuka.web.id/dashboard";
        portalLink.className = "btn btn-nav-outline";
        portalLink.textContent = "Kembali ke My-SUKA";
        navActions.appendChild(portalLink);
    }

    ambilRiwayatLaporan();
});

function bukaPreviewFoto(src) {
    const modalEl = document.getElementById("modalPreviewFoto");
    const imgEl = document.getElementById("imgPreviewPenuh");
    if (!modalEl || !imgEl || !src) return;

    imgEl.src = src;
    const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
    modal.show();
}

function formatWaktuLengkap(isoString) {
    if (!isoString) return "-";
    const dateObj = new Date(isoString);
    if (Number.isNaN(dateObj.getTime())) return "-";

    const tanggal = dateObj.toLocaleDateString("id-ID", {
        timeZone: "Asia/Jakarta",
        weekday: "long",
        day: "numeric",
        month: "long",
        year: "numeric"
    });
    const waktu = dateObj.toLocaleTimeString("id-ID", {
        timeZone: "Asia/Jakarta",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false
    }).replace(/\./g, ":");

    return `${tanggal}, ${waktu} WIB`;
}

function getStatusMeta(rawStatus) {
    const statusLower = rawStatus ? rawStatus.toLowerCase() : "pending";

    if (statusLower === "pending" || statusLower === "baru") {
        return {
            key: "pending",
            group: "proses",
            badgeStyle: "background-color: var(--ds-status-new, #5E6E63); color: #FFFFFF;",
            iconClass: "bi-circle-fill",
            label: "Baru"
        };
    }
    if (statusLower === "accepted" || statusLower === "diverifikasi" || statusLower === "diproses") {
        return {
            key: "accepted",
            group: "proses",
            badgeStyle: "background-color: var(--ds-status-process, #1C5DA8); color: #FFFFFF;",
            iconClass: "bi-arrow-repeat",
            label: "Diproses"
        };
    }
    if (statusLower === "completed" || statusLower === "selesai") {
        return {
            key: "completed",
            group: "selesai",
            badgeStyle: "background-color: var(--ds-status-done, #1B7A43); color: #FFFFFF;",
            iconClass: "bi-check-circle-fill",
            label: "Selesai"
        };
    }
    if (statusLower === "rejected" || statusLower === "ditolak") {
        return {
            key: "rejected",
            group: "ditolak",
            badgeStyle: "background-color: var(--ds-status-reject, #B3261E); color: #FFFFFF;",
            iconClass: "bi-x-circle-fill",
            label: "Ditolak"
        };
    }

    return {
        key: statusLower,
        group: "proses",
        badgeStyle: "background-color: var(--ds-status-new, #5E6E63); color: #FFFFFF;",
        iconClass: "bi-circle-fill",
        label: rawStatus || "Baru"
    };
}

function resolvePhotoUrl(report) {
    return resolveSafePhotoUrl(report, API_BASE_URL, "https://placehold.co/300x200?text=Tidak+Ada+Foto");
}

async function ambilRiwayatLaporan() {
    const listLaporan = document.getElementById("listLaporan");
    const loadingData = document.getElementById("loadingData");
    const dataKosong = document.getElementById("dataKosong");
    const dashboardContent = document.getElementById("dashboardContent");

    const statTotal = document.getElementById("statTotal");
    const statProses = document.getElementById("statProses");
    const statSelesai = document.getElementById("statSelesai");
    const statDitolak = document.getElementById("statDitolak");

    try {
        const response = await apiFetch(`${API_BASE_URL}/api/reports/me`, {
            method: "GET"
        });

        if (response.status === 401) {
            forceLogoutExpired(currentAuthSource);
            return;
        }

        if (!response.ok) {
            const errorData = await response.json().catch(() => ({}));
            throw new Error(
                errorData.detail || errorData.message || `Request gagal (${response.status})`
            );
        }

        const reports = await response.json();
        loadingData.classList.add("d-none");

        if (!reports || reports.length === 0) {
            dataKosong.classList.remove("d-none");
            return;
        }

        if (dashboardContent) dashboardContent.classList.remove("d-none");

        let countTotal = reports.length;
        let countProses = 0;
        let countSelesai = 0;
        let countDitolak = 0;
        const cardsHtml = [];

        reports.forEach(report => {
            const meta = getStatusMeta(report.status);

            if (meta.group === "proses") {
                countProses++;
            } else if (meta.group === "selesai") {
                countSelesai++;
            } else if (meta.group === "ditolak") {
                countDitolak++;
            }

            cardsHtml.push(buatCardLaporan(report, meta));
        });

        listLaporan.innerHTML = cardsHtml.join("");
        listLaporan.querySelectorAll(".img-laporan").forEach((img) => {
            img.addEventListener("click", () => bukaPreviewFoto(img.src));
            img.addEventListener("error", () => {
                img.src = "https://placehold.co/300x200?text=Gagal+Memuat+Foto";
            }, { once: true });
        });

        if (statTotal) statTotal.textContent = countTotal;
        if (statProses) statProses.textContent = countProses;
        if (statSelesai) statSelesai.textContent = countSelesai;
        if (statDitolak) statDitolak.textContent = countDitolak;

    } catch (error) {
        console.error("Error Fetching Reports:", error);
        loadingData.textContent = "";
        const errBox = document.createElement("div");
        errBox.className = "alert py-4 text-center";
        errBox.style.cssText = "background-color: #FDECEA; color: var(--ds-status-reject, #B3261E); border-radius: 16px; border: 1px solid #F5C2BE; font-size: 14px;";
        const icon = document.createElement("i");
        icon.className = "bi bi-exclamation-triangle fs-3 d-block mb-2";
        errBox.appendChild(icon);
        errBox.appendChild(document.createTextNode(error.message || "Terjadi kesalahan saat memuat laporan."));
        loadingData.appendChild(errBox);
    }
}

function buatCardLaporan(report, meta) {
    const waktuDilaporkan = formatWaktuLengkap(report.created_at);
    const waktuUpdate = formatWaktuLengkap(report.updated_at);
    const fotoUrl = resolvePhotoUrl(report);
    const kategori = report.category || report.final_category || "-";

    let infoWaktuStatusHtml = "";
    if (meta.key === "accepted") {
        infoWaktuStatusHtml = `
            <span style="font-size: 12px; color: var(--ds-status-process, #1C5DA8); font-weight: 600;">
                <i class="bi bi-arrow-repeat me-1"></i> Diterima & Diproses: ${waktuUpdate}
            </span>`;
    } else if (meta.key === "completed") {
        infoWaktuStatusHtml = `
            <span style="font-size: 12px; color: var(--ds-status-done, #1B7A43); font-weight: 600;">
                <i class="bi bi-check-circle-fill me-1"></i> Selesai: ${waktuUpdate}
            </span>`;
    } else if (meta.key === "rejected") {
        infoWaktuStatusHtml = `
            <span style="font-size: 12px; color: var(--ds-status-reject, #B3261E); font-weight: 600;">
                <i class="bi bi-x-circle-fill me-1"></i> Ditolak: ${waktuUpdate}
            </span>`;
    }

    return `
        <div class="card card-custom mb-4 overflow-hidden">
            <div class="row g-0">
                <div class="col-md-3 img-laporan-wrapper">
                    <img src="${escapeHtml(fotoUrl)}" title="Klik untuk memperbesar foto" class="img-laporan" alt="Foto Fasilitas">
                </div>
                <div class="col-md-9 d-flex flex-column justify-content-center">
                    <div class="card-body p-4">
                        <div class="d-flex justify-content-between align-items-start gap-2 mb-2">
                            <h3 class="card-title fw-bold mb-0" style="font-size: 18px; color: var(--ds-text-main, #14261B);">${escapeHtml(kategori)}</h3>
                            <span class="status-badge" style="${meta.badgeStyle}">
                                <i class="bi ${meta.iconClass}"></i> ${escapeHtml(meta.label)}
                            </span>
                        </div>
                        <p class="fw-semibold mb-2" style="font-size: 13px; color: var(--ds-primary, #155E38);">
                            <i class="bi bi-geo-alt-fill me-1"></i> ${escapeHtml(report.location || "-")}
                        </p>
                        <p class="card-text mb-3" style="font-size: 14px; color: var(--ds-text-muted, #44574B);">
                            ${escapeHtml(report.description || "-")}
                        </p>
                        <div class="d-flex flex-column gap-1 mt-auto pt-3" style="border-top: 1px solid var(--ds-border, #D5E2DA);">
                            <span style="font-size: 12px; color: var(--ds-text-muted, #44574B);">
                                <i class="bi bi-clock-history me-1"></i> Dilaporkan: ${escapeHtml(waktuDilaporkan)}
                            </span>
                            ${infoWaktuStatusHtml}
                            ${report.admin_note ? `
                            <span class="mt-1" style="font-size: 12px; color: var(--ds-status-reject, #B3261E); font-weight: 600;" title="Alasan Penolakan/Catatan Admin">
                                <i class="bi bi-exclamation-circle-fill me-1"></i> Alasan Penolakan: ${escapeHtml(report.admin_note)}
                            </span>` : ""}
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `;
}