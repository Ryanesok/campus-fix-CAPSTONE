// frontend/js/dashboard.js
const API_BASE_URL = window.CampusFixCommon.getApiBaseUrl();
const { appUrl } = window.CampusFixCommon;
const { fetchCurrentSession, isRedirecting, scheduleIdleWarning } = window.CampusFixSession;

const MYSUKA_PORTAL_DASHBOARD = "https://mysuka.web.id/dashboard";

document.addEventListener("DOMContentLoaded", async () => {
    const linkBuatLaporan = document.getElementById("linkBuatLaporan");
    const linkRiwayat = document.getElementById("linkRiwayat");
    const linkAdmin = document.getElementById("linkAdmin");
    if (linkBuatLaporan) linkBuatLaporan.href = appUrl("index.html");
    if (linkRiwayat) linkRiwayat.href = appUrl("pages/riwayat.html");
    if (linkAdmin) linkAdmin.href = appUrl("pages/admin.html");

    const me = await fetchCurrentSession(API_BASE_URL);
    if (!me) {
        if (!isRedirecting()) window.location.href = appUrl("pages/login.html");
        return;
    }

    const profile = me.profile || {};
    const authSource = me.auth_source || "local";

    const nameEl = document.getElementById("profileName");
    const metaEl = document.getElementById("profileMeta");
    const roleEl = document.getElementById("profileRole");
    const photoEl = document.getElementById("profilePhoto");
    const actionContainer = document.getElementById("portalActionContainer");
    const navActions = document.getElementById("navActions");

    if (nameEl) nameEl.textContent = profile.full_name || "Pengguna CampusFix";
    if (metaEl) {
        const parts = [];
        if (profile.nim_nip) parts.push(`NIM/NIP: ${profile.nim_nip}`);
        if (profile.email) parts.push(profile.email);
        metaEl.textContent = parts.join(" • ") || `ID: ${me.id}`;
    }
    if (roleEl) {
        roleEl.textContent = me.role === "admin" ? "Admin" : "Pelapor";
    }
    if (photoEl && profile.photo_url && String(profile.photo_url).startsWith("https://")) {
        photoEl.src = profile.photo_url;
    }

    if (me.role === "admin") {
        const adminCol = document.getElementById("adminCardCol");
        if (adminCol) adminCol.classList.remove("d-none");
    }

    const configuredKembaliTarget = window.CAMPUSFIX_CONFIG.kembaliTarget;
    const kembaliMode = ["auto", "mysuka", "login"].includes(configuredKembaliTarget)
        ? configuredKembaliTarget
        : "auto";
    const kembaliTarget = kembaliMode === "mysuka" || (kembaliMode === "auto" && authSource === "mysuka")
        ? MYSUKA_PORTAL_DASHBOARD
        : appUrl("pages/login.html?kembali=1");
    const cardButton = document.createElement("a");
    cardButton.href = kembaliTarget;
    cardButton.className = "btn btn-ds-primary";
    cardButton.textContent = "Kembali";
    if (actionContainer) actionContainer.appendChild(cardButton);

    if (navActions) {
        const navButton = document.createElement("a");
        navButton.href = kembaliTarget;
        navButton.className = "btn btn-outline-light btn-sm";
        navButton.textContent = "Kembali";
        navActions.appendChild(navButton);
    }

    if (me.session) {
        scheduleIdleWarning(me.session, authSource);
    }
});
