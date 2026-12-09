const API_BASE_URL = window.CampusFixCommon.getApiBaseUrl();
const { escapeHtml, resolveSafePhotoUrl, appUrl, applyContextTheme } = window.CampusFixCommon;
const { apiFetch, fetchCurrentSession, forceLogoutExpired, isRedirecting, logoutAndRedirect, scheduleIdleWarning } = window.CampusFixSession;

let currentAuthSource = "local";

let semuaDataLaporan = [];
let chartCategoryInstance = null;
let chartTrendInstance = null;

function getThemeColor(varName, fallback) {
    if (typeof window !== "undefined" && typeof window.getComputedStyle === "function" && document.documentElement) {
        const val = window.getComputedStyle(document.documentElement).getPropertyValue(varName).trim();
        if (val) return val;
    }
    return fallback;
}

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

document.addEventListener("DOMContentLoaded", async () => {

    const me = await fetchCurrentSession(API_BASE_URL);
    if (!me || me.role !== "admin") {
        if (isRedirecting()) return;
        alert("Akses ditolak! Anda bukan admin.");
        window.location.href = appUrl("pages/login.html");
        return;
    }

    currentAuthSource = me.auth_source || "local";
    if (typeof applyContextTheme === "function") {
        applyContextTheme(currentAuthSource);
    }
    if (me.session) {
        scheduleIdleWarning(me.session, currentAuthSource);
    }

    const subnavDashboard = document.getElementById("subnavDashboard");
    if (subnavDashboard) subnavDashboard.href = appUrl("pages/dashboard.html");

    ambilStatistikAdmin();
    ambilSemuaLaporan();

    const filterBulanStats = document.getElementById("filterBulanStats");
    if (filterBulanStats) {
        filterBulanStats.addEventListener("change", (e) => {
            ambilStatistikAdmin(e.target.value);
        });
    }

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

    const btnLogout = document.getElementById("btnLogout");
    if (btnLogout) {
        if (currentAuthSource === "mysuka") {
            const portalLink = document.createElement("a");
            portalLink.href = "https://mysuka.web.id/dashboard";
            portalLink.className = "btn btn-nav-logout";
            portalLink.textContent = "Kembali ke My-SUKA";
            btnLogout.replaceWith(portalLink);
        } else {
            btnLogout.addEventListener("click", () => {
                logoutAndRedirect(API_BASE_URL);
            });
        }
    }

    const modalFotoLaporan = document.getElementById("modalFotoLaporan");
    if (modalFotoLaporan) {
        modalFotoLaporan.addEventListener("click", () => bukaLightboxAdmin(modalFotoLaporan.src));
    }

    const lightboxFotoAdmin = document.getElementById("lightboxFotoAdmin");
    if (lightboxFotoAdmin) {
        lightboxFotoAdmin.addEventListener("click", tutupLightboxAdmin);
    }

    const tbodyLaporan = document.getElementById("tbodyLaporan");
    if (tbodyLaporan) {
        tbodyLaporan.addEventListener("click", (e) => {
            const btn = e.target.closest("button[data-report-id]");
            if (!btn) return;
            const reportId = btn.getAttribute("data-report-id");
            const report = semuaDataLaporan.find((r) => String(r.id) === reportId);
            if (report) {
                bukaModalProses(report);
            }
        });
    }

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

// --- HELPER TANGGAL WIB MURNI (TANPA KONVERSI UTC) ---
const NAMA_BULAN_PENDEK = ["", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"];
const NAMA_BULAN_PANJANG = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"];

function formatTanggalYmdPendek(ymd) {
    if (!ymd || typeof ymd !== "string") return "-";
    const parts = ymd.split("-");
    if (parts.length !== 3) return ymd;
    const bulanIdx = parseInt(parts[1], 10);
    return `${parts[2]} ${NAMA_BULAN_PENDEK[bulanIdx] || parts[1]}`;
}

function formatBulanYmPanjang(ym) {
    if (!ym || typeof ym !== "string") return "-";
    const parts = ym.split("-");
    if (parts.length !== 2) return ym;
    const bulanIdx = parseInt(parts[1], 10);
    return `${NAMA_BULAN_PANJANG[bulanIdx] || parts[1]} ${parts[0]}`;
}

function formatLabelKategoriStats(rawCat) {
    const mapLabel = {
        "AC": "AC",
        "KURSI": "Kursi",
        "LAMPU": "Lampu",
        "PROYEKTOR": "Proyektor",
        "LAINNYA": "Lainnya"
    };
    const key = (rawCat || "").toUpperCase();
    return mapLabel[key] || rawCat || "Lainnya";
}

// --- STATISTIK BULANAN ADMIN ---
async function ambilStatistikAdmin(monthParam = "") {
    const alertErr = document.getElementById("statsAlertError");
    const periodeLabel = document.getElementById("statsPeriodeLabel");
    if (alertErr) alertErr.classList.add("d-none");

    const query = monthParam ? `?month=${encodeURIComponent(monthParam)}` : "";

    try {
        const response = await apiFetch(`${API_BASE_URL}/api/admin/stats/summary${query}`, {
            method: "GET"
        });

        if (response.status === 401) {
            forceLogoutExpired(currentAuthSource);
            return;
        }

        if (response.status === 403) {
            alert("Akses ditolak! Anda tidak memiliki hak akses admin.");
            window.location.href = appUrl("pages/login.html");
            return;
        }

        if (!response.ok) {
            const errData = await response.json().catch(() => ({}));
            const msg = Array.isArray(errData.detail)
                ? errData.detail.map(item => item.msg).join(", ")
                : (errData.detail || errData.message || `Gagal memuat statistik (${response.status})`);
            throw new Error(msg);
        }

        const data = await response.json();
        renderStatistikAdmin(data);
    } catch (error) {
        console.error("Error Fetching Admin Stats:", error);
        if (periodeLabel) periodeLabel.textContent = "Ringkasan statistik bulanan tidak tersedia.";
        if (alertErr) {
            alertErr.textContent = error.message || "Terjadi kesalahan saat memuat statistik dashboard.";
            alertErr.classList.remove("d-none");
        }
    }
}

function renderStatistikAdmin(data) {
    const period = data.period || {};
    const totals = data.totals || {};
    const byCategory = Array.isArray(data.by_category) ? data.by_category : [];
    const dailyTrend = Array.isArray(data.daily_trend) ? data.daily_trend : [];
    const aiMatch = data.ai_match;

    // Sinkronkan input pemilih bulan
    const filterBulanStats = document.getElementById("filterBulanStats");
    if (filterBulanStats && period.month) {
        filterBulanStats.value = period.month;
        if (period.is_current_month) {
            filterBulanStats.max = period.month;
        }
    }

    // Label periode
    const periodeLabel = document.getElementById("statsPeriodeLabel");
    if (periodeLabel && period.month) {
        const namaBulan = formatBulanYmPanjang(period.month);
        const rentang = (period.start && period.end)
            ? ` (${formatTanggalYmdPendek(period.start)} – ${formatTanggalYmdPendek(period.end)} WIB)`
            : "";
        periodeLabel.textContent = `Periode: ${namaBulan}${rentang}`;
    }

    // Kartu angka utama
    const broken = Number(totals.broken || 0);
    const inProgress = Number(totals.in_progress || 0);
    const completed = Number(totals.completed || 0);
    const prevMonth = Number(totals.previous_month || 0);
    const changePercent = totals.change_percent;

    document.getElementById("statBrokenCount").textContent = broken;
    document.getElementById("statInProgressCount").textContent = inProgress;
    document.getElementById("statCompletedCount").textContent = completed;

    // Trend badge perbandingan bulan lalu (tangani null dengan aman)
    const trendBadge = document.getElementById("statTrendBadge");
    const prevMonthText = document.getElementById("statPrevMonthText");

    if (changePercent === null || changePercent === undefined || Number.isNaN(Number(changePercent))) {
        trendBadge.innerHTML = `<i class="bi bi-dash"></i> Baru`;
        trendBadge.setAttribute("style", "background-color: rgba(255,255,255,0.16); color: #FFFFFF;");
        prevMonthText.textContent = `Bulan lalu: ${prevMonth} laporan`;
    } else {
        const numPct = Number(changePercent);
        if (numPct > 0) {
            trendBadge.innerHTML = `<i class="bi bi-arrow-up-short"></i> +${numPct.toFixed(1)}%`;
            trendBadge.setAttribute("style", "background-color: #FEF3E7; color: var(--ds-status-warning, #A8540A);");
        } else if (numPct < 0) {
            trendBadge.innerHTML = `<i class="bi bi-arrow-down-short"></i> ${numPct.toFixed(1)}%`;
            trendBadge.setAttribute("style", "background-color: var(--ds-primary-soft, #E4F1E8); color: var(--ds-primary, #155E38);");
        } else {
            trendBadge.innerHTML = `<i class="bi bi-dash"></i> 0%`;
            trendBadge.setAttribute("style", "background-color: rgba(255,255,255,0.16); color: #FFFFFF;");
        }
        prevMonthText.textContent = `vs ${prevMonth} bulan lalu`;
    }

    // Kartu Akurasi AI (tampilkan hanya jika ai_match != null)
    const mainCols = document.querySelectorAll(".stats-main-col");
    const cardAiCol = document.getElementById("cardAiAccuracyCol");

    if (aiMatch && typeof aiMatch === "object") {
        mainCols.forEach(col => {
            col.classList.remove("col-md-4");
            col.classList.add("col-md-3");
        });
        cardAiCol.classList.remove("d-none");

        const pct = typeof aiMatch.percent === "number" ? aiMatch.percent.toFixed(1) : "0.0";
        document.getElementById("statAiPercent").textContent = `${pct}%`;
        document.getElementById("statAiDetail").textContent = `${aiMatch.matched ?? 0} dari ${aiMatch.checked ?? 0} laporan cocok`;
    } else {
        cardAiCol.classList.add("d-none");
        mainCols.forEach(col => {
            col.classList.remove("col-md-3");
            col.classList.add("col-md-4");
        });
    }

    renderChartKategori(byCategory);
    renderChartTrenHarian(dailyTrend);
}

function renderChartKategori(byCategory) {
    const emptyEl = document.getElementById("emptyChartCategory");
    const wrapperEl = document.getElementById("wrapperChartCategory");
    const canvas = document.getElementById("chartByCategory");
    if (!canvas || typeof Chart === "undefined") return;

    const totalKategori = byCategory.reduce((acc, item) => acc + Number(item.count || 0), 0);

    if (chartCategoryInstance) {
        chartCategoryInstance.destroy();
        chartCategoryInstance = null;
    }

    if (byCategory.length === 0 || totalKategori === 0) {
        wrapperEl.classList.add("d-none");
        emptyEl.classList.remove("d-none");
        return;
    }

    emptyEl.classList.add("d-none");
    wrapperEl.classList.remove("d-none");

    const primaryColor = getThemeColor("--ds-primary", "#155E38");
    const infoColor = getThemeColor("--ds-status-process", "#1C5DA8");
    const secondaryColor = getThemeColor("--ds-secondary-gold", "#C59B27");
    const primaryDarkColor = getThemeColor("--ds-primary-dark", "#0F4A2C");
    const mutedColor = getThemeColor("--ds-text-muted", "#5E6E63");

    const labels = byCategory.map(item => formatLabelKategoriStats(item.category));
    const values = byCategory.map(item => Number(item.count || 0));

    chartCategoryInstance = new Chart(canvas.getContext("2d"), {
        type: "bar",
        data: {
            labels,
            datasets: [{
                label: "Jumlah Kerusakan",
                data: values,
                backgroundColor: [primaryColor, infoColor, secondaryColor, primaryDarkColor, mutedColor],
                borderRadius: 8,
                maxBarThickness: 42
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: (ctx) => ` ${ctx.parsed.y} laporan`
                    }
                }
            },
            scales: {
                x: {
                    grid: { display: false },
                    ticks: {
                        color: getThemeColor("--ds-text-main", "#14261B"),
                        font: { family: "'Plus Jakarta Sans', sans-serif", size: 12, weight: "600" }
                    }
                },
                y: {
                    beginAtZero: true,
                    ticks: {
                        precision: 0,
                        color: getThemeColor("--ds-text-muted", "#44574B"),
                        font: { family: "'Plus Jakarta Sans', sans-serif", size: 12 }
                    },
                    grid: { color: getThemeColor("--ds-primary-soft", "#E4F1E8") }
                }
            }
        }
    });
}

function renderChartTrenHarian(dailyTrend) {
    const emptyEl = document.getElementById("emptyChartTrend");
    const wrapperEl = document.getElementById("wrapperChartTrend");
    const canvas = document.getElementById("chartDailyTrend");
    if (!canvas || typeof Chart === "undefined") return;

    const totalHarian = dailyTrend.reduce((acc, item) => acc + Number(item.count || 0), 0);

    if (chartTrendInstance) {
        chartTrendInstance.destroy();
        chartTrendInstance = null;
    }

    if (dailyTrend.length === 0 || totalHarian === 0) {
        wrapperEl.classList.add("d-none");
        emptyEl.classList.remove("d-none");
        return;
    }

    emptyEl.classList.add("d-none");
    wrapperEl.classList.remove("d-none");

    const primaryColor = getThemeColor("--ds-primary", "#155E38");
    const labels = dailyTrend.map(item => formatTanggalYmdPendek(item.date));
    const values = dailyTrend.map(item => Number(item.count || 0));

    chartTrendInstance = new Chart(canvas.getContext("2d"), {
        type: "line",
        data: {
            labels,
            datasets: [{
                label: "Laporan Diterima",
                data: values,
                borderColor: primaryColor,
                backgroundColor: "rgba(21, 94, 56, 0.12)",
                borderWidth: 2.5,
                fill: true,
                tension: 0.3,
                pointBackgroundColor: primaryColor,
                pointBorderColor: "#FFFFFF",
                pointBorderWidth: 1.5,
                pointRadius: 3.5,
                pointHoverRadius: 5
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: (ctx) => ` ${ctx.parsed.y} laporan`
                    }
                }
            },
            scales: {
                x: {
                    grid: { display: false },
                    ticks: {
                        maxRotation: 0,
                        autoSkip: true,
                        maxTicksLimit: 10,
                        color: getThemeColor("--ds-text-muted", "#44574B"),
                        font: { family: "'Plus Jakarta Sans', sans-serif", size: 12 }
                    }
                },
                y: {
                    beginAtZero: true,
                    ticks: {
                        precision: 0,
                        color: getThemeColor("--ds-text-muted", "#44574B"),
                        font: { family: "'Plus Jakarta Sans', sans-serif", size: 12 }
                    },
                    grid: { color: getThemeColor("--ds-primary-soft", "#E4F1E8") }
                }
            }
        }
    });
}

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

// Palet Warna Status sesuai Panduan Design System SuperApp & token --ms-*
function getStatusMeta(rawStatus) {
    const statusLower = rawStatus ? rawStatus.toLowerCase() : "pending";
    if (statusLower === "pending" || statusLower === "baru") {
        return {
            key: "pending",
            badgeStyle: "background-color: var(--ds-status-new, #5E6E63); color: #FFFFFF;",
            iconClass: "bi-circle-fill",
            text: "Baru",
            isFinal: false
        };
    }
    if (statusLower === "accepted") {
        return {
            key: "accepted",
            badgeStyle: "background-color: var(--ds-status-process, #1C5DA8); color: #FFFFFF;",
            iconClass: "bi-arrow-repeat",
            text: "Diproses",
            isFinal: false
        };
    }
    if (statusLower === "completed") {
        return {
            key: "completed",
            badgeStyle: "background-color: var(--ds-status-done, #1B7A43); color: #FFFFFF;",
            iconClass: "bi-check-circle-fill",
            text: "Selesai",
            isFinal: true
        };
    }
    if (statusLower === "rejected") {
        return {
            key: "rejected",
            badgeStyle: "background-color: var(--ds-status-reject, #B3261E); color: #FFFFFF;",
            iconClass: "bi-x-circle-fill",
            text: "Ditolak",
            isFinal: true
        };
    }
    return {
        key: statusLower,
        badgeStyle: "background-color: var(--ds-status-new, #5E6E63); color: #FFFFFF;",
        iconClass: "bi-circle-fill",
        text: rawStatus || "Baru",
        isFinal: false
    };
}

// Resolusi URL foto
function resolvePhotoUrl(report) {
    return resolveSafePhotoUrl(report, API_BASE_URL, "https://placehold.co/400x300?text=Tidak+Ada+Foto");
}

// --- AMBIL DATA LAPORAN ---
async function ambilSemuaLaporan() {
    const tbodyLaporan = document.getElementById("tbodyLaporan");
    const dataKosongRow = document.getElementById("dataKosongRow");
    
    tbodyLaporan.innerHTML = `
        <tr id="loadingRow">
            <td colspan="5" class="text-center py-5" style="color: var(--ds-text-muted, #44574B);">
                <div class="spinner-border spinner-border-sm mb-2" style="color: var(--ds-primary, #155E38);" role="status"></div>
                <br>Memuat data laporan...
            </td>
        </tr>
    `;
    dataKosongRow.classList.add("d-none");

    try {
        const response = await apiFetch(`${API_BASE_URL}/api/admin/reports`, {
            method: "GET"
        });

        if (response.status === 401) {
            forceLogoutExpired(currentAuthSource);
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
        tbodyLaporan.innerHTML = `<tr><td colspan="5" class="text-center py-4" style="color: var(--ds-status-reject, #B3261E);">Terjadi kesalahan saat memuat data.</td></tr>`;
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

        const btnClass = statusMeta.isFinal ? "btn-ds-detail" : "btn-ds-primary";
        const btnLabel = statusMeta.isFinal ? "Detail" : `Proses <i class="bi bi-arrow-right ms-1"></i>`;

        const tr = document.createElement("tr");
        tr.innerHTML = `
            <td class="px-4">
                <div class="fw-semibold" style="color: var(--ds-text-main, #14261B); font-size: 13px;">${escapeHtml(waktu.singkat)}</div>
                <div style="color: var(--ds-text-muted, #44574B); font-size: 12px;">${escapeHtml(waktu.jam)}</div>
            </td>
            <td class="fw-semibold" style="color: var(--ds-text-main, #14261B);">${escapeHtml(report.category || "-")}</td>
            <td class="text-truncate" style="max-width: 220px; color: var(--ds-text-muted, #44574B); font-size: 13px;">${escapeHtml(report.location || "-")}</td>
            <td>
                <span class="status-badge" style="${statusMeta.badgeStyle}">
                    <i class="bi ${statusMeta.iconClass}"></i> ${escapeHtml(statusMeta.text)}
                </span>
            </td>
            <td class="px-4 text-end">
                <button type="button" class="btn btn-sm ${btnClass} px-3 py-1" data-report-id="${escapeHtml(String(report.id))}">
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
function bukaModalProses(report) {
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

function showProsesError(message) {
    const alertProses = document.getElementById("alertProses");
    alertProses.className = "alert py-2 mb-3";
    alertProses.setAttribute("style", "background-color: #FDECEA; color: #B3261E; border: 1px solid #F5C2BE; border-radius: 10px; font-size: 13px;");
    alertProses.textContent = message;
    alertProses.classList.remove("d-none");
}

async function prosesPembaruanStatus(e) {
    e.preventDefault();
    
    const reportId = document.getElementById("modalReportId").value;
    const newStatus = document.getElementById("selectTindakan").value;
    const adminNote = document.getElementById("inputAlasanTolak").value.trim();
    const btnSimpan = document.getElementById("btnSimpanStatus");
    const alertProses = document.getElementById("alertProses");

    if (newStatus === "rejected" && (!adminNote || adminNote.length > 1000)) {
        showProsesError(adminNote
            ? "Alasan penolakan maksimal 1000 karakter."
            : "Alasan penolakan wajib diisi.");
        return;
    }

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

        const response = await apiFetch(`${API_BASE_URL}/api/admin/reports/${reportId}/status`, {
            method: "PATCH",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(payload)
        });

        if (response.ok) {
            if (document.activeElement) {
                document.activeElement.blur();
            }
            const modalEl = document.getElementById('modalProsesLaporan');
            const modalInstance = bootstrap.Modal.getInstance(modalEl);
            modalInstance.hide();

            const bulanAktif = document.getElementById("filterBulanStats")?.value || "";
            ambilStatistikAdmin(bulanAktif);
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
        showProsesError(error.message);
    } finally {
        btnSimpan.disabled = false;
        btnSimpan.textContent = "Simpan Perubahan";
    }
}