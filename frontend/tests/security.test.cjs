const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const frontendRoot = path.resolve(__dirname, "..");

function createPageContext(elements = {}) {
    const document = {
        body: null,
        cookie: "",
        addEventListener() {},
        getElementById(id) {
            return elements[id] || null;
        },
        createElement() {
            return { innerHTML: "" };
        },
    };
    const window = {
        CAMPUSFIX_CONFIG: { API_BASE_URL: "https://api.example.test" },
        CampusFixSession: {
            fetchCurrentSession() {},
            forceLogoutExpired() {},
            logoutAndRedirect() {},
            scheduleIdleWarning() {},
        },
    };
    const context = vm.createContext({ document, window, console, URL });

    for (const script of ["common.js"]) {
        vm.runInContext(
            fs.readFileSync(path.join(frontendRoot, "js", script), "utf8"),
            context,
            { filename: script },
        );
    }

    return context;
}

function loadScript(context, filename) {
    vm.runInContext(
        fs.readFileSync(path.join(frontendRoot, "js", filename), "utf8"),
        context,
        { filename },
    );
}

const injection = "<img src=x onerror=alert(1)>";
const escapedInjection = "&lt;img src=x onerror=alert(1)&gt;";

test("admin report table renders location input as escaped text", () => {
    const rows = [];
    const elements = {
        tbodyLaporan: {
            innerHTML: "",
            appendChild(row) {
                rows.push(row);
            },
        },
        dataKosongRow: { classList: { add() {}, remove() {} } },
    };
    const context = createPageContext(elements);
    loadScript(context, "admin.js");
    context.report = {
        id: "report-1",
        category: "AC",
        location: injection,
        status: "pending",
        created_at: "2026-12-01T10:00:00+07:00",
    };

    vm.runInContext("renderTabel([report])", context);

    assert.equal(rows.length, 1);
    assert.ok(rows[0].innerHTML.includes(escapedInjection));
    assert.ok(!rows[0].innerHTML.includes(injection));
});

test("reporter history card renders location input as escaped text", () => {
    const context = createPageContext();
    loadScript(context, "riwayat.js");
    context.report = {
        id: "report-1",
        category: "AC",
        location: injection,
        description: "Unit rusak",
        status: "pending",
        created_at: "2026-12-01T10:00:00+07:00",
        updated_at: "2026-12-01T10:00:00+07:00",
        photo_url: "https://storage.example.test/report.png",
    };

    const html = vm.runInContext(
        "buatCardLaporan(report, getStatusMeta(report.status))",
        context,
    );

    assert.ok(html.includes(escapedInjection));
    assert.ok(!html.includes(injection));
});
