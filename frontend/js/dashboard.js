// frontend/js/dashboard.js
const API_BASE_URL = window.CampusFixCommon.getApiBaseUrl();
const { appUrl } = window.CampusFixCommon;
const { fetchCurrentSession, logoutAndRedirect, scheduleIdleWarning } = window.CampusFixSession;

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
        window.location.href = appUrl("pages/login.html");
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

    if (authSource === "mysuka") {
        const portalBtn = document.createElement("a");
        portalBtn.href = MYSUKA_PORTAL_DASHBOARD;
        portalBtn.className = "btn btn-ds-primary";
        portalBtn.textContent = "Kembali ke My-SUKA";
        if (actionContainer) actionContainer.appendChild(portalBtn);

        if (navActions) {
            const navPortal = document.createElement("a");
            navPortal.href = MYSUKA_PORTAL_DASHBOARD;
            navPortal.className = "btn btn-outline-light btn-sm";
            navPortal.textContent = "Kembali ke My-SUKA";
            navActions.appendChild(navPortal);
        }
    } else {
        const logoutBtn = document.createElement("button");
        logoutBtn.type = "button";
        logoutBtn.className = "btn btn-outline-danger";
        logoutBtn.textContent = "Logout / Keluar";
        logoutBtn.addEventListener("click", () => logoutAndRedirect(API_BASE_URL));
        if (actionContainer) actionContainer.appendChild(logoutBtn);
    }

    if (me.session) {
        scheduleIdleWarning(me.session, authSource);
    }
});
