const API_BASE_URL = window.CampusFixCommon.getApiBaseUrl();
const { appUrl, apiFetch, buildSsoStartUrl, applyContextTheme } = window.CampusFixCommon;
const { clearAuthSession, fetchCurrentSession } = window.CampusFixSession;

function resetThemeToLocal() {
    if (typeof applyContextTheme === "function") {
        applyContextTheme("local");
    }
}

function resolveSsoStartUrl(apiBaseUrl) {
    if (typeof buildSsoStartUrl === "function") {
        return buildSsoStartUrl(apiBaseUrl);
    }
    const cleanBase = String(apiBaseUrl || "").trim().replace(/\/+$/, "");
    if (!cleanBase || cleanBase === "/campusfix") {
        return "/campusfix/sso-start";
    }
    return cleanBase.endsWith("/campusfix")
        ? `${cleanBase}/sso-start`
        : `${cleanBase}/campusfix/sso-start`;
}

function extractApiError(data, fallbackMsg) {
    if (!data) return fallbackMsg;
    if (Array.isArray(data.detail)) {
        return data.detail.map(err => err.msg).join(", ");
    }
    return data.detail || data.message || fallbackMsg;
}

document.addEventListener("DOMContentLoaded", async () => {
    const formLogin = document.getElementById("formLogin");
    const loginAlert = document.getElementById("loginAlert");
    const btnSsoLogin = document.getElementById("btnSsoLogin");

    if (btnSsoLogin) {
        btnSsoLogin.href = resolveSsoStartUrl(API_BASE_URL);
    }

    const params = new URLSearchParams(window.location.search);
    if (params.get("expired") === "1") {
        clearAuthSession();
        resetThemeToLocal();
        window.history.replaceState({}, document.title, window.location.pathname);
        loginAlert.className = "alert alert-ds alert-warning py-2 text-center";
        loginAlert.textContent = "Sesi login Anda telah berakhir karena tidak aktif terlalu lama. Silakan masuk kembali.";
        loginAlert.classList.remove("d-none");
    } else if (params.get("kembali") === "1") {
        resetThemeToLocal();
        params.delete("kembali");
        const query = params.toString();
        const cleanUrl = `${window.location.pathname}${query ? `?${query}` : ""}${window.location.hash}`;
        window.history.replaceState({}, document.title, cleanUrl);
    } else {
        const me = await fetchCurrentSession(API_BASE_URL, { redirectOn401: false });
        if (me) {
            const target = me.role === "admin" ? "pages/admin.html" : "pages/dashboard.html";
            window.location.href = appUrl(target);
            return;
        }
        resetThemeToLocal();
    }

    if (formLogin) {
        formLogin.addEventListener("submit", async (e) => {
            e.preventDefault();

            const email = document.getElementById("loginEmail").value.trim();
            const password = document.getElementById("loginPassword").value;
            const btnLogin = document.getElementById("btnLogin");

            btnLogin.disabled = true;
            btnLogin.textContent = "Memeriksa...";
            loginAlert.classList.add("d-none");

            try {
                const response = await apiFetch(`${API_BASE_URL}/api/auth/login`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ email, password })
                });

                const data = await response.json().catch(() => ({}));

                if (response.ok) {
                    const role = (data.user && data.user.role) || data.role || "reporter";
                    if (data.token) {
                        localStorage.setItem("campusfix_token", data.token);
                    }
                    localStorage.setItem("campusfix_auth_source", "local");
                    resetThemeToLocal();

                    loginAlert.className = "alert alert-ds alert-success py-2 text-center";
                    loginAlert.textContent = "Login berhasil! Mengalihkan...";
                    loginAlert.classList.remove("d-none");

                    setTimeout(() => {
                        window.location.href = appUrl(role === "admin" ? "pages/admin.html" : "pages/dashboard.html");
                    }, 500);
                } else {
                    loginAlert.className = "alert alert-ds alert-danger py-2 text-center";
                    loginAlert.textContent = extractApiError(data, "Email atau password salah!");
                    loginAlert.classList.remove("d-none");
                }
            } catch (error) {
                console.error("Error Login:", error);
                loginAlert.className = "alert alert-ds alert-danger py-2 text-center";
                loginAlert.textContent = "Gagal terhubung ke server. Pastikan backend aktif.";
                loginAlert.classList.remove("d-none");
            } finally {
                btnLogin.disabled = false;
                btnLogin.textContent = "Masuk Lokal";
            }
        });
    }
});