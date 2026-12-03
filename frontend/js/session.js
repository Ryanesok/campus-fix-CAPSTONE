// frontend/js/session.js
(function () {
    const LOGIN_REL_PATH = "pages/login.html";
    const MYSUKA_LOGIN_URL = "https://mysuka.web.id/login";
    let idleTimerId = null;
    let expireTimerId = null;

    function clearAuthSession() {
        localStorage.removeItem("campusfix_token");
        localStorage.removeItem("campusfix_role");
        localStorage.removeItem("campusfix_token_exp");
    }

    function loginUrl(query = "") {
        const base = window.CampusFixCommon.appUrl(LOGIN_REL_PATH);
        return query ? `${base}?${query}` : base;
    }

    function forceLogoutExpired(authSource = "local") {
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

    async function fetchCurrentSession(apiBaseUrl) {
        try {
            const resp = await window.CampusFixCommon.apiFetch(`${apiBaseUrl}/api/auth/me`, {
                method: "GET",
            });
            if (!resp.ok) {
                return null;
            }
            return await resp.json();
        } catch {
            return null;
        }
    }

    function scheduleIdleWarning(sessionInfo, authSource = "local") {
        if (idleTimerId) clearTimeout(idleTimerId);
        if (expireTimerId) clearTimeout(expireTimerId);
        if (!sessionInfo || !sessionInfo.expires_at) return;

        const expMs = new Date(sessionInfo.expires_at).getTime();
        if (Number.isNaN(expMs)) return;

        const warningMs = Number(sessionInfo.idle_warning_seconds || 120) * 1000;
        const now = Date.now();
        const msUntilExpire = Math.max(0, expMs - now);
        const msUntilWarn = Math.max(0, msUntilExpire - warningMs);

        idleTimerId = setTimeout(() => {
            const banner = document.getElementById("idleWarningBanner");
            if (banner) banner.classList.remove("d-none");
        }, msUntilWarn);

        expireTimerId = setTimeout(() => {
            forceLogoutExpired(authSource);
        }, msUntilExpire);
    }

    window.CampusFixSession = {
        clearAuthSession,
        forceLogoutExpired,
        logoutAndRedirect,
        fetchCurrentSession,
        scheduleIdleWarning,
    };
})();
