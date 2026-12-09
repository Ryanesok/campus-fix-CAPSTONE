(function () {
    if (window.CampusFixSession) {
        return;
    }

    const LOGIN_REL_PATH = "pages/login.html";
    const MYSUKA_LOGIN_URL = "https://mysuka.web.id/login";
    let idleShouldWarn = false;
    let idleTimerId = null;
    let expireTimerId = null;
    let activeAuthSource = localStorage.getItem("campusfix_auth_source") || "local";
    let redirecting = false;

    function syncTheme(authSource) {
        if (window.CampusFixCommon && typeof window.CampusFixCommon.applyContextTheme === "function") {
            window.CampusFixCommon.applyContextTheme(authSource);
        }
    }

    function clearAuthSession() {
        localStorage.removeItem("campusfix_token");
        localStorage.removeItem("campusfix_role");
        localStorage.removeItem("campusfix_token_exp");
        localStorage.removeItem("campusfix_auth_source");
        syncTheme("local");
    }

    function loginUrl(query = "") {
        const base = window.CampusFixCommon.appUrl(LOGIN_REL_PATH);
        return query ? `${base}?${query}` : base;
    }

    function forceLogoutExpired(authSource = activeAuthSource) {
        redirecting = true;
        clearAuthSession();
        if (authSource === "mysuka") {
            window.location.href = MYSUKA_LOGIN_URL;
            return;
        }
        window.location.href = loginUrl("expired=1");
    }

    async function logoutAndRedirect(apiBaseUrl) {
        try {
            if (apiBaseUrl) {
                await window.CampusFixCommon.apiFetch(`${apiBaseUrl}/api/auth/logout`, {
                    method: "POST",
                });
            }
        } catch {
            // ignore network errors on logout
        }
        clearAuthSession();
        window.location.href = loginUrl();
    }

    async function fetchCurrentSession(apiBaseUrl, { redirectOn401 = true } = {}) {
        try {
            const fetchSession = redirectOn401
                ? apiFetch
                : window.CampusFixCommon.apiFetch;
            const resp = await fetchSession(`${apiBaseUrl}/api/auth/me`, {
                method: "GET",
            });
            if (!resp.ok) {
                if (resp.status === 401) {
                    clearAuthSession();
                }
                return null;
            }
            const me = await resp.json();
            activeAuthSource = me.auth_source || "local";
            localStorage.setItem("campusfix_auth_source", activeAuthSource);
            syncTheme(activeAuthSource);
            return me;
        } catch {
            return null;
        }
    }

    async function apiFetch(url, options = {}) {
        const response = await window.CampusFixCommon.apiFetch(url, options);
        if (response.status === 401) {
            forceLogoutExpired(activeAuthSource);
        }
        return response;
    }

    function isRedirecting() {
        return redirecting;
    }

    function getIdleBanner() {
        let banner = document.getElementById("idleWarningBanner");
        if (!banner && document.body) {
            banner = document.createElement("div");
            banner.id = "idleWarningBanner";
            banner.className = "alert alert-warning d-none m-3 text-center";
            banner.setAttribute("role", "alert");
            banner.textContent =
                "Sesi Anda akan segera berakhir karena tidak ada aktivitas. Anda akan diarahkan ke halaman login.";
            document.body.prepend(banner);
        }
        return banner;
    }

    function hideIdleBanner() {
        const banner = document.getElementById("idleWarningBanner");
        if (banner) banner.classList.add("d-none");
    }

    function retryRefresh(authSource) {
        if (idleTimerId) clearTimeout(idleTimerId);
        if (expireTimerId) clearTimeout(expireTimerId);
        if (idleShouldWarn) {
            const banner = getIdleBanner();
            if (banner) banner.classList.remove("d-none");
        }
        idleTimerId = setTimeout(() => refreshSchedule(authSource), 30000);
    }

    // Server memperpanjang expires_at setiap aksi nyata, jadi timer klien tidak boleh dipercaya
    // sendiri: sebelum memperingatkan atau logout, baca ulang /api/auth/me (bukan aktivitas).
    async function refreshSchedule(authSource) {
        let apiBaseUrl = "";
        try {
            apiBaseUrl = window.CampusFixCommon.getApiBaseUrl();
        } catch {
            return;
        }
        let resp;
        try {
            resp = await window.CampusFixCommon.apiFetch(`${apiBaseUrl}/api/auth/me`, { method: "GET" });
        } catch {
            // Jaringan bermasalah: jangan logout paksa, coba lagi sebentar lagi.
            retryRefresh(authSource);
            return;
        }
        if (resp.status === 401) {
            forceLogoutExpired(authSource);
            return;
        }
        if (!resp.ok) {
            retryRefresh(authSource);
            return;
        }
        const me = await resp.json().catch(() => null);
        if (me && me.session) {
            scheduleIdleWarning(me.session, authSource);
        }
    }

    function scheduleIdleWarning(sessionInfo, authSource = "local") {
        activeAuthSource = authSource;
        localStorage.setItem("campusfix_auth_source", activeAuthSource);
        syncTheme(activeAuthSource);
        if (idleTimerId) clearTimeout(idleTimerId);
        if (expireTimerId) clearTimeout(expireTimerId);
        if (!sessionInfo || !sessionInfo.expires_at) return;

        const expMs = new Date(sessionInfo.expires_at).getTime();
        if (Number.isNaN(expMs)) return;

        const warningMs = Number(sessionInfo.idle_warning_seconds || 120) * 1000;
        const msUntilExpire = Math.max(0, expMs - Date.now());

        if (msUntilExpire > warningMs) {
            hideIdleBanner();
            // Cek ulang tepat saat jendela peringatan dimulai.
            idleTimerId = setTimeout(() => {
                idleShouldWarn = true;
                // Jika sesi sudah diperpanjang, refreshSchedule menjadwalkan ulang dan menyembunyikan banner.
                refreshSchedule(authSource).then(() => {
                    const banner = getIdleBanner();
                    if (banner && idleShouldWarn) banner.classList.remove("d-none");
                });
            }, msUntilExpire - warningMs);
            idleShouldWarn = false;
        } else {
            const banner = getIdleBanner();
            if (banner) banner.classList.remove("d-none");
            idleShouldWarn = true;
            // Di jendela peringatan, cek ulang berkala agar banner hilang bila sesi sudah diperpanjang.
            idleTimerId = setTimeout(() => refreshSchedule(authSource), 20000);
        }

        // Saat batas habis, verifikasi ke server dulu: 401 berarti logout, selain itu jadwal ulang.
        expireTimerId = setTimeout(() => refreshSchedule(authSource), msUntilExpire + 1000);
    }

    window.CampusFixSession = {
        clearAuthSession,
        forceLogoutExpired,
        logoutAndRedirect,
        apiFetch,
        fetchCurrentSession,
        isRedirecting,
        scheduleIdleWarning,
    };
})();