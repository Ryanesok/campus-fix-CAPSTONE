(function () {
    if (window.CampusFixCommon) {
        return;
    }

    const HTML_ESCAPE_MAP = {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
    };

    function escapeHtml(value) {
        if (value === null || value === undefined) return "";
        return String(value).replace(/[&<>"']/g, (ch) => HTML_ESCAPE_MAP[ch]);
    }

    function applyContextTheme(authSource) {
        const isMysuka = authSource === "mysuka";
        if (typeof document !== "undefined" && document.documentElement) {
            if (isMysuka) {
                document.documentElement.setAttribute("data-theme", "mysuka");
            } else {
                document.documentElement.removeAttribute("data-theme");
            }
        }
        if (typeof document !== "undefined" && typeof document.getElementById === "function") {
            const superNavbar = document.getElementById("superappNavbar");
            const nativeNavbar = document.getElementById("nativeNavbar");
            if (superNavbar && superNavbar.classList) {
                if (isMysuka) {
                    superNavbar.classList.remove("d-none");
                } else {
                    superNavbar.classList.add("d-none");
                }
            }
            if (nativeNavbar && nativeNavbar.classList) {
                if (isMysuka) {
                    nativeNavbar.classList.add("d-none");
                } else {
                    nativeNavbar.classList.remove("d-none");
                }
            }
        }
    }

    function getApiBaseUrl() {
        const url = window.CAMPUSFIX_CONFIG && window.CAMPUSFIX_CONFIG.API_BASE_URL;
        if (typeof url === "string" && url.trim()) {
            return url.trim().replace(/\/+$/, "");
        }
        const msg = "Konfigurasi API_BASE_URL tidak ditemukan. Periksa js/config.js.";
        if (document.body) {
            const existing = document.getElementById("campusfixConfigError");
            if (!existing) {
                const banner = document.createElement("div");
                banner.id = "campusfixConfigError";
                banner.className = "alert alert-danger m-3 text-center";
                banner.textContent = msg;
                document.body.prepend(banner);
            }
        }
        throw new Error(msg);
    }

    function buildSsoStartUrl(apiBaseUrl) {
        const cleanBase = String(apiBaseUrl || "").trim().replace(/\/+$/, "");
        if (!cleanBase || cleanBase === "/campusfix") {
            return "/campusfix/sso-start";
        }
        if (cleanBase.endsWith("/campusfix")) {
            return `${cleanBase}/sso-start`;
        }
        return `${cleanBase}/campusfix/sso-start`;
    }

    function isExpectedStorageHost(hostname, apiBaseUrl) {
        if (!hostname) return false;
        const lower = hostname.toLowerCase();
        if (lower.endsWith(".supabase.co") || lower === "placehold.co") {
            return true;
        }
        try {
            const apiHost = new URL(apiBaseUrl).hostname.toLowerCase();
            if (lower === apiHost) return true;
        } catch {
            // ignore malformed apiBaseUrl
        }
        return false;
    }

    function resolveSafePhotoUrl(report, apiBaseUrl, fallbackUrl) {
        const rawUrl = (report && (report.photo_url || report.image_url || report.photo || report.foto_url)) || "";
        if (!rawUrl || typeof rawUrl !== "string") {
            return fallbackUrl;
        }
        const trimmed = rawUrl.trim();
        if (!trimmed || trimmed.toLowerCase().startsWith("data:") || trimmed.toLowerCase().startsWith("javascript:")) {
            return fallbackUrl;
        }
        if (trimmed.startsWith("/")) {
            return `${apiBaseUrl}${trimmed}`;
        }
        try {
            const parsed = new URL(trimmed);
            const isLocalHttp =
                parsed.protocol === "http:" &&
                (parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1");
            if (parsed.protocol !== "https:" && !isLocalHttp) {
                return fallbackUrl;
            }
            if (!isLocalHttp && !isExpectedStorageHost(parsed.hostname, apiBaseUrl)) {
                return fallbackUrl;
            }
            return parsed.href;
        } catch {
            return fallbackUrl;
        }
    }

    function getBasePath() {
        const configured = window.CAMPUSFIX_CONFIG && window.CAMPUSFIX_CONFIG.BASE_PATH;
        if (typeof configured === "string" && configured.trim()) {
            return configured.trim().replace(/\/+$/, "");
        }
        const pathname = window.location && window.location.pathname ? window.location.pathname : "";
        if (pathname === "/campusfix" || pathname.startsWith("/campusfix/")) {
            return "/campusfix";
        }
        return "";
    }

    function appUrl(relPath) {
        const cleanRel = String(relPath || "").replace(/^\/+/, "");
        const base = getBasePath();
        if (base) {
            return `${base}/${cleanRel}`;
        }
        const inPages = window.location && window.location.pathname.includes("/pages/");
        if (inPages) {
            return cleanRel.startsWith("pages/") ? cleanRel.slice("pages/".length) : `../${cleanRel}`;
        }
        return cleanRel;
    }

    function getCookie(name) {
        const cookies = document.cookie ? document.cookie.split(";") : [];
        for (const item of cookies) {
            const [k, ...rest] = item.trim().split("=");
            if (k === name) {
                return decodeURIComponent(rest.join("="));
            }
        }
        return "";
    }

    function getCsrfToken() {
        return getCookie("campusfix_csrf");
    }

    async function apiFetch(url, options = {}) {
        const opts = { ...options };
        const method = (opts.method || "GET").toUpperCase();
        const headers = new Headers(opts.headers || {});
        const legacyToken = localStorage.getItem("campusfix_token");
        if (legacyToken && !headers.has("Authorization")) {
            headers.set("Authorization", `Bearer ${legacyToken}`);
        }
        if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
            const csrf = getCsrfToken();
            if (csrf && !headers.has("X-CSRF-Token")) {
                headers.set("X-CSRF-Token", csrf);
            }
        }
        opts.headers = headers;
        opts.credentials = "include";
        return fetch(url, opts);
    }

    // Sinkronisasi awal sebelum fetch /api/auth/me untuk mencegah FOUC pada sesi My-SUKA
    try {
        const hintedSource = typeof localStorage !== "undefined"
            ? localStorage.getItem("campusfix_auth_source")
            : null;
        if (hintedSource === "mysuka") {
            applyContextTheme("mysuka");
        }
    } catch {
        // ignore storage access errors
    }

    window.CampusFixCommon = {
        escapeHtml,
        applyContextTheme,
        getApiBaseUrl,
        buildSsoStartUrl,
        resolveSafePhotoUrl,
        getBasePath,
        appUrl,
        getCsrfToken,
        apiFetch,
    };
})();