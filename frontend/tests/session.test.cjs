const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const frontendRoot = path.join(__dirname, "..");
const src = fs.readFileSync(path.join(frontendRoot, "js", "session.js"), "utf8");

function setup({ meResponses = [], authSource = "local", location: providedLocation }) {
    const timers = [];
    const clearedTimers = [];
    const classes = new Set(["d-none"]);
    const banner = {
        id: "idleWarningBanner",
        classList: {
            add: (c) => classes.add(c),
            remove: (c) => classes.delete(c),
        },
    };
    const location = providedLocation || { href: "" };
    const store = { campusfix_token: "x", campusfix_auth_source: authSource };
    const queue = [...meResponses];
    const window = {
        location,
        CampusFixCommon: {
            getApiBaseUrl: () => "https://api.test",
            appUrl: (p) => p,
            apiFetch: async () => {
                const response = queue.shift();
                if (response instanceof Error) throw response;
                return response;
            },
        },
    };
    const ctx = vm.createContext({
        window,
        document: { getElementById: () => banner, body: null },
        localStorage: {
            removeItem: (k) => delete store[k],
            getItem: (k) => store[k],
            setItem: (k, v) => { store[k] = v; },
        },
        setTimeout: (fn, ms) => {
            timers.push({ fn, ms });
            return timers.length;
        },
        clearTimeout: (id) => clearedTimers.push(id),
        Date,
        Number,
        console,
    });
    vm.runInContext(src, ctx);
    return { session: window.CampusFixSession, timers, clearedTimers, classes, location, store };
}

const soon = (ms) => new Date(Date.now() + ms).toISOString();
const flush = () => new Promise((r) => setImmediate(r));

test("far-off expiry schedules a re-check, not a logout", () => {
    const { session, timers, location } = setup({ meResponses: [] });
    session.scheduleIdleWarning(
        { expires_at: soon(10 * 60 * 1000), idle_warning_seconds: 120 },
        "mysuka",
    );
    assert.equal(location.href, "");
    assert.equal(timers.length, 2);
});

test("401 on re-check forces logout to My-SUKA login", async () => {
    const { session, timers, location } = setup({ meResponses: [{ status: 401, ok: false }] });
    session.scheduleIdleWarning({ expires_at: soon(500), idle_warning_seconds: 120 }, "mysuka");
    timers[timers.length - 1].fn();
    await flush();
    assert.equal(location.href, "https://mysuka.web.id/login");
});

test("local expiry redirects to the local login with expired=1", async () => {
    const { session, timers, location } = setup({ meResponses: [{ status: 401, ok: false }] });
    session.scheduleIdleWarning({ expires_at: soon(500), idle_warning_seconds: 120 }, "local");
    timers[timers.length - 1].fn();
    await flush();
    assert.equal(location.href, "pages/login.html?expired=1");
});

test("login-page session check with no session does not redirect or show expired alert", async () => {
    const callbacks = {};
    const alertClasses = new Set(["d-none"]);
    const loginAlert = {
        className: "",
        textContent: "",
        classList: {
            add: (name) => alertClasses.add(name),
            remove: (name) => alertClasses.delete(name),
        },
    };
    const elements = {
        formLogin: { addEventListener() {} },
        loginAlert,
        btnSsoLogin: {},
    };
    const location = { href: "", pathname: "/pages/login.html", search: "", hash: "" };
    const sessionContext = setup({
        meResponses: [{ status: 401, ok: false }],
        location,
    });
    const window = {
        location,
        history: { replaceState() {} },
        CAMPUSFIX_CONFIG: { API_BASE_URL: "https://api.test" },
        CampusFixCommon: {
            getApiBaseUrl: () => "https://api.test",
            appUrl: (value) => value,
            apiFetch: async () => ({ status: 401, ok: false }),
        },
        CampusFixSession: {
            clearAuthSession() {},
            fetchCurrentSession: sessionContext.session.fetchCurrentSession,
        },
    };
    const document = {
        title: "Masuk",
        addEventListener: (event, handler) => { callbacks[event] = handler; },
        getElementById: (id) => elements[id] || null,
    };
    const context = vm.createContext({ window, document, URLSearchParams, console });
    vm.runInContext(fs.readFileSync(path.join(frontendRoot, "js", "login.js"), "utf8"), context);

    await callbacks.DOMContentLoaded();

    assert.equal(location.href, "");
    assert.equal(sessionContext.session.isRedirecting(), false);
    assert.equal(alertClasses.has("d-none"), true);
    assert.equal(loginAlert.textContent, "");
});

test("extended session reschedules and hides the banner", async () => {
    const extended = {
        status: 200,
        ok: true,
        json: async () => ({
            session: { expires_at: soon(20 * 60 * 1000), idle_warning_seconds: 120 },
        }),
    };
    const { session, timers, classes, location } = setup({ meResponses: [extended] });
    session.scheduleIdleWarning({ expires_at: soon(60 * 1000), idle_warning_seconds: 120 }, "local");
    assert.equal(classes.has("d-none"), false); // inside warning window: banner shown
    timers[timers.length - 1].fn(); // 20s re-check
    await flush();
    await flush();
    assert.equal(classes.has("d-none"), true);
    assert.equal(location.href, "");
});

test("refresh failure at the warning-window start shows the banner", async () => {
    const { session, timers, classes } = setup({
        meResponses: [{ status: 503, ok: false }],
    });
    session.scheduleIdleWarning(
        { expires_at: soon(5 * 60 * 1000), idle_warning_seconds: 120 },
        "local",
    );

    timers[0].fn();
    await flush();

    assert.equal(classes.has("d-none"), false);
    assert.equal(timers[2].ms, 30000);
});

test("network and non-OK failures in the warning window keep the banner visible", async () => {
    for (const failure of [new Error("offline"), { status: 503, ok: false }]) {
        const { session, timers, clearedTimers, classes } = setup({
            meResponses: [failure],
        });
        session.scheduleIdleWarning({ expires_at: soon(60 * 1000), idle_warning_seconds: 120 }, "local");
        assert.equal(classes.has("d-none"), false);

        timers[0].fn();
        await flush();

        assert.equal(classes.has("d-none"), false);
        assert.deepEqual(clearedTimers, [1, 2]);
        assert.equal(timers[2].ms, 30000);
    }
});

test("any shared apiFetch 401 uses the session redirect helper", async () => {
    for (const [authSource, target] of [
        ["local", "pages/login.html?expired=1"],
        ["mysuka", "https://mysuka.web.id/login"],
    ]) {
        const { session, location } = setup({
            meResponses: [{ status: 401, ok: false }],
            authSource,
        });
        await session.apiFetch("https://api.test/api/reports");
        assert.equal(location.href, target);
    }

    for (const filename of ["app.js", "admin.js", "riwayat.js"]) {
        const pageSource = fs.readFileSync(path.join(frontendRoot, "js", filename), "utf8");
        assert.match(pageSource, /apiFetch,[^}]*\} = window\.CampusFixSession/);
    }
    const dashboardSource = fs.readFileSync(
        path.join(frontendRoot, "js", "dashboard.js"),
        "utf8",
    );
    assert.match(dashboardSource, /fetchCurrentSession/);
    assert.match(dashboardSource, /isRedirecting/);
});

test("frontend config defaults kembaliTarget to auto", () => {
    const window = {};
    vm.runInContext(
        fs.readFileSync(path.join(frontendRoot, "js", "config.js"), "utf8"),
        vm.createContext({ window }),
    );
    assert.equal(window.CAMPUSFIX_CONFIG.kembaliTarget, "auto");
});

test("kembali=1 keeps the login form visible and strips the query parameter", async () => {
    const callbacks = {};
    const listeners = {};
    const replacements = [];
    let sessionFetches = 0;
    const formLogin = {
        addEventListener: (event, handler) => { listeners[event] = handler; },
    };
    const loginAlert = {
        classList: { add() {}, remove() {} },
    };
    const btnSsoLogin = {};
    const elements = { formLogin, loginAlert, btnSsoLogin };
    const window = {
        CAMPUSFIX_CONFIG: { API_BASE_URL: "https://api.test" },
        location: { pathname: "/pages/login.html", search: "?kembali=1", hash: "" },
        history: { replaceState: (...args) => replacements.push(args) },
        CampusFixCommon: {
            getApiBaseUrl: () => "https://api.test",
            appUrl: (value) => value,
            apiFetch: async () => ({ ok: true, json: async () => ({}) }),
        },
        CampusFixSession: {
            clearAuthSession() {},
            fetchCurrentSession: async () => { sessionFetches += 1; return { role: "reporter" }; },
        },
    };
    const document = {
        title: "Masuk",
        addEventListener: (event, handler) => { callbacks[event] = handler; },
        getElementById: (id) => elements[id] || null,
    };
    const context = vm.createContext({ window, document, URLSearchParams, console });
    vm.runInContext(fs.readFileSync(path.join(frontendRoot, "js", "login.js"), "utf8"), context);

    await callbacks.DOMContentLoaded();

    assert.equal(sessionFetches, 0);
    assert.equal(typeof listeners.submit, "function");
    assert.equal(replacements[0][2], "/pages/login.html");
});

test("Kembali buttons select target by mode and auth source without side effects", async () => {
    for (const kembaliTarget of ["auto", "mysuka", "login", "unknown"]) {
        for (const authSource of ["local", "mysuka"]) {
            const callbacks = {};
            const cardButtons = [];
            const navButtons = [];
            const cookie = "session-cookie";
            const storage = {
                campusfix_token: "existing-token",
                campusfix_auth_source: authSource,
            };
            const location = { href: "" };
            let logoutCalls = 0;
            let apiCalls = 0;
            const elements = {
                profileName: {},
                profileMeta: {},
                profileRole: {},
                profilePhoto: {},
                portalActionContainer: { appendChild: (element) => cardButtons.push(element) },
                navActions: { appendChild: (element) => navButtons.push(element) },
            };
            const window = {
                CAMPUSFIX_CONFIG: { API_BASE_URL: "https://api.test", kembaliTarget },
                CampusFixCommon: {
                    getApiBaseUrl: () => "https://api.test",
                    appUrl: (value) => value,
                    apiFetch: () => { apiCalls += 1; },
                },
                CampusFixSession: {
                    fetchCurrentSession: async () => ({
                        id: "profile-id",
                        role: "reporter",
                        auth_source: authSource,
                        profile: {},
                        session: null,
                    }),
                    isRedirecting: () => false,
                    scheduleIdleWarning() {},
                    logoutAndRedirect: () => { logoutCalls += 1; },
                },
                location,
            };
            const document = {
                addEventListener: (event, handler) => { callbacks[event] = handler; },
                getElementById: (id) => elements[id] || null,
                cookie,
                createElement: (tagName) => ({
                    tagName,
                    addEventListener() { throw new Error("Kembali must remain a plain anchor"); },
                    click() { location.href = this.href; },
                }),
            };
            const context = vm.createContext({
                window,
                document,
                console,
                localStorage: {
                    getItem: (key) => storage[key],
                    setItem: (key, value) => { storage[key] = value; },
                    removeItem: (key) => { delete storage[key]; },
                },
            });
            vm.runInContext(
                fs.readFileSync(path.join(frontendRoot, "js", "dashboard.js"), "utf8"),
                context,
            );
            await callbacks.DOMContentLoaded();

            const effectiveMode = ["auto", "mysuka", "login"].includes(kembaliTarget)
                ? kembaliTarget
                : "auto";
            const expectedHref = effectiveMode === "mysuka"
                || (effectiveMode === "auto" && authSource === "mysuka")
                ? "https://mysuka.web.id/dashboard"
                : "pages/login.html?kembali=1";
            assert.equal(cardButtons.length, 1);
            assert.equal(navButtons.length, 1);
            assert.equal(cardButtons[0].textContent, "Kembali");
            assert.equal(navButtons[0].textContent, "Kembali");
            assert.equal(cardButtons[0].href, expectedHref);
            assert.equal(navButtons[0].href, expectedHref);
            cardButtons[0].click();
            navButtons[0].click();
            assert.equal(location.href, expectedHref);
            assert.equal(logoutCalls, 0);
            assert.equal(apiCalls, 0);
            assert.deepEqual(storage, {
                campusfix_token: "existing-token",
                campusfix_auth_source: authSource,
            });
            assert.equal(document.cookie, cookie);
        }
    }
});

test("login page builds /campusfix/sso-start without duplicating /campusfix", async () => {
    for (const [apiBaseUrl, expectedHref] of [
        ["/campusfix", "/campusfix/sso-start"],
        ["http://127.0.0.1:8000", "http://127.0.0.1:8000/campusfix/sso-start"],
        ["https://campusfix.ahmadnajib.eu.cc/campusfix", "https://campusfix.ahmadnajib.eu.cc/campusfix/sso-start"],
    ]) {
        const callbacks = {};
        const btnSsoLogin = { href: "" };
        const loginAlert = { className: "", textContent: "", classList: { add() {}, remove() {} } };
        const elements = {
            formLogin: { addEventListener() {} },
            loginAlert,
            btnSsoLogin,
        };
        const window = {
            CAMPUSFIX_CONFIG: { API_BASE_URL: apiBaseUrl },
            location: { href: "", pathname: "/campusfix/pages/login.html", search: "", hash: "" },
            history: { replaceState() {} },
            CampusFixSession: {
                clearAuthSession() {},
                fetchCurrentSession: async () => null,
            },
        };
        const document = {
            title: "Masuk",
            body: null,
            cookie: "",
            addEventListener: (event, handler) => { callbacks[event] = handler; },
            getElementById: (id) => elements[id] || null,
        };
        const context = vm.createContext({ window, document, URLSearchParams, URL, Headers, console });
        vm.runInContext(fs.readFileSync(path.join(frontendRoot, "js", "common.js"), "utf8"), context);
        vm.runInContext(fs.readFileSync(path.join(frontendRoot, "js", "login.js"), "utf8"), context);

        await callbacks.DOMContentLoaded();

        assert.equal(btnSsoLogin.href, expectedHref);
    }
});

test("appUrl resolves page paths cleanly under /campusfix/dashboard", () => {
    const window = {
        CAMPUSFIX_CONFIG: { API_BASE_URL: "/campusfix" },
        location: { pathname: "/campusfix/dashboard" },
    };
    const document = { body: null, cookie: "" };
    const context = vm.createContext({ window, document, URL, Headers, console });
    vm.runInContext(fs.readFileSync(path.join(frontendRoot, "js", "common.js"), "utf8"), context);

    assert.equal(window.CampusFixCommon.appUrl("index.html"), "/campusfix/index.html");
    assert.equal(window.CampusFixCommon.appUrl("pages/riwayat.html"), "/campusfix/pages/riwayat.html");
    assert.equal(window.CampusFixCommon.appUrl("pages/admin.html"), "/campusfix/pages/admin.html");
    assert.equal(window.CampusFixCommon.appUrl("pages/login.html"), "/campusfix/pages/login.html");
});

test("context-aware theming activates data-theme=mysuka only for mysuka sessions without hiding native navbar", async () => {
    const attrs = {};
    const nativeClasses = new Set();
    const elements = {
        nativeNavbar: { classList: { add: (c) => nativeClasses.add(c), remove: (c) => nativeClasses.delete(c) } },
    };
    const storage = {};
    const window = {
        CAMPUSFIX_CONFIG: { API_BASE_URL: "https://api.test" },
        location: { href: "", pathname: "/campusfix/dashboard" },
    };
    const document = {
        body: null,
        cookie: "",
        documentElement: {
            setAttribute: (k, v) => { attrs[k] = v; },
            removeAttribute: (k) => { delete attrs[k]; },
        },
        getElementById: (id) => elements[id] || null,
    };
    const context = vm.createContext({
        window,
        document,
        URL,
        Headers,
        console,
        localStorage: {
            getItem: (k) => storage[k] || null,
            setItem: (k, v) => { storage[k] = v; },
            removeItem: (k) => { delete storage[k]; },
        },
        fetch: async () => ({
            ok: true,
            status: 200,
            json: async () => ({ auth_source: "mysuka", role: "reporter" }),
        }),
    });

    vm.runInContext(fs.readFileSync(path.join(frontendRoot, "js", "common.js"), "utf8"), context);
    vm.runInContext(fs.readFileSync(path.join(frontendRoot, "js", "session.js"), "utf8"), context);

    const me = await window.CampusFixSession.fetchCurrentSession("https://api.test");
    assert.equal(me.auth_source, "mysuka");
    assert.equal(attrs["data-theme"], "mysuka");
    assert.equal(nativeClasses.has("d-none"), false);

    window.CampusFixSession.clearAuthSession();
    assert.equal(attrs["data-theme"], undefined);
    assert.equal(nativeClasses.has("d-none"), false);

    for (const relHtml of ["index.html", "pages/dashboard.html", "pages/riwayat.html", "pages/admin.html"]) {
        const html = fs.readFileSync(path.join(frontendRoot, relHtml), "utf8");
        assert.equal(html.includes("superapp-navbar"), false, `${relHtml} must not include superapp-navbar`);
        assert.equal(html.includes('/assets/design/v1/tokens.css'), true, `${relHtml} must load tokens.css`);
        assert.equal(html.includes('id="nativeNavbar"'), true, `${relHtml} must keep nativeNavbar`);
    }

    for (const relHtml of ["index.html", "pages/riwayat.html", "pages/admin.html"]) {
        const html = fs.readFileSync(path.join(frontendRoot, relHtml), "utf8");
        assert.equal(html.includes('href="dashboard.html"') || html.includes('href="pages/dashboard.html"'), true, `${relHtml} must include link back to dashboard.html`);
    }

    for (const relHtml of ["index.html", "pages/admin.html"]) {
        const html = fs.readFileSync(path.join(frontendRoot, relHtml), "utf8");
        assert.equal(html.includes("rgba(28, 93, 168"), false, `${relHtml} must not hardcode focus ring rgba`);
        assert.equal(html.includes("color-mix(in srgb, var(--ms-color-focus"), true, `${relHtml} must derive focus ring from --ms-color-focus`);
    }
});