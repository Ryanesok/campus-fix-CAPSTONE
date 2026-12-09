(function () {
    if (window.__campusfixDashboardInitialized) {
        return;
    }
    window.__campusfixDashboardInitialized = true;

    const MYSUKA_DASHBOARD_URL = "https://mysuka.web.id/dashboard";
    const FALLBACK_AVATAR_URL = "https://placehold.co/128x128?text=User";

    function resolveKembaliHref(authSource) {
        const rawTarget = (window.CAMPUSFIX_CONFIG && window.CAMPUSFIX_CONFIG.kembaliTarget) || "auto";
        const mode = ["auto", "mysuka", "login"].includes(rawTarget) ? rawTarget : "auto";
        const shouldUseMysuka = mode === "mysuka" || (mode === "auto" && authSource === "mysuka");

        if (shouldUseMysuka) {
            return MYSUKA_DASHBOARD_URL;
        }
        return window.CampusFixCommon.appUrl("pages/login.html?kembali=1");
    }

    function createPlainKembaliLink(href, className) {
        const anchor = document.createElement("a");
        anchor.href = href;
        anchor.textContent = "Kembali";
        anchor.className = className;
        return anchor;
    }

    document.addEventListener("DOMContentLoaded", async () => {
        const { getApiBaseUrl, appUrl, resolveSafePhotoUrl, applyContextTheme } = window.CampusFixCommon;
        const { fetchCurrentSession, isRedirecting, scheduleIdleWarning } = window.CampusFixSession;

        const apiBaseUrl = getApiBaseUrl();
        const me = await fetchCurrentSession(apiBaseUrl);

        if (!me) {
            if (!isRedirecting()) {
                window.location.href = appUrl("pages/login.html");
            }
            return;
        }

        const authSource = me.auth_source || localStorage.getItem("campusfix_auth_source") || "local";
        if (typeof applyContextTheme === "function") {
            applyContextTheme(authSource);
        }
        if (me.session) {
            scheduleIdleWarning(me.session, authSource);
        }

        // Perbarui tautan kartu agar tetap valid di bawah subpath /campusfix/dashboard
        const linkBuatLaporan = document.getElementById("linkBuatLaporan");
        if (linkBuatLaporan) {
            linkBuatLaporan.href = appUrl("index.html");
        }

        const linkRiwayat = document.getElementById("linkRiwayat");
        if (linkRiwayat) {
            linkRiwayat.href = appUrl("pages/riwayat.html");
        }

        const linkAdmin = document.getElementById("linkAdmin");
        if (linkAdmin) {
            linkAdmin.href = appUrl("pages/admin.html");
        }

        const adminCardCol = document.getElementById("adminCardCol");
        if (adminCardCol && me.role === "admin") {
            adminCardCol.classList.remove("d-none");
        }

        // Tampilkan informasi profil pengguna menggunakan textContent (aman dari XSS)
        const profile = me.profile || {};
        const displayName = profile.full_name || profile.name || me.full_name || me.name || me.email || "Pengguna CampusFix";
        const metaParts = [];
        if (profile.nim || me.nim) metaParts.push(`NIM: ${profile.nim || me.nim}`);
        if (profile.email || me.email) metaParts.push(profile.email || me.email);

        const profileNameEl = document.getElementById("profileName");
        if (profileNameEl) {
            profileNameEl.textContent = displayName;
        }

        const profileMetaEl = document.getElementById("profileMeta");
        if (profileMetaEl) {
            profileMetaEl.textContent = metaParts.length > 0 ? metaParts.join(" • ") : `Sumber login: ${authSource}`;
        }

        const profileRoleEl = document.getElementById("profileRole");
        if (profileRoleEl) {
            profileRoleEl.textContent = me.role === "admin" ? "Admin Fasilitas" : "Pelapor";
        }

        const profilePhotoEl = document.getElementById("profilePhoto");
        if (profilePhotoEl) {
            const photoSource = { photo_url: profile.avatar_url || profile.photo_url || me.avatar_url || "" };
            profilePhotoEl.src = typeof resolveSafePhotoUrl === "function"
                ? resolveSafePhotoUrl(photoSource, apiBaseUrl, FALLBACK_AVATAR_URL)
                : FALLBACK_AVATAR_URL;
        }

        // Pasang tautan Kembali di navbar & kartu profil tanpa efek samping logout
        const kembaliHref = resolveKembaliHref(authSource);

        const navActions = document.getElementById("navActions");
        if (navActions) {
            navActions.appendChild(
                createPlainKembaliLink(kembaliHref, "btn btn-outline-light btn-sm px-3")
            );
        }

        const portalActionContainer = document.getElementById("portalActionContainer");
        if (portalActionContainer) {
            portalActionContainer.appendChild(
                createPlainKembaliLink(kembaliHref, "btn btn-outline-success btn-sm px-3")
            );
        }
    });
})();