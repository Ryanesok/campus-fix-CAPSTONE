const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const adminSource = fs.readFileSync(
    path.join(__dirname, "..", "js", "admin.js"),
    "utf8",
);

function setupAdminForm(note, response) {
    let apiCalls = 0;
    let alerts = 0;
    const classes = new Set(["d-none"]);
    const alertProses = {
        className: "",
        textContent: "",
        style: "",
        classList: {
            add: (name) => classes.add(name),
            remove: (name) => classes.delete(name),
        },
        setAttribute: (name, value) => {
            if (name === "style") alertProses.style = value;
        },
    };
    const elements = {
        modalReportId: { value: "report-id" },
        selectTindakan: { value: "rejected" },
        inputAlasanTolak: { value: note },
        btnSimpanStatus: { disabled: false, innerHTML: "", textContent: "" },
        alertProses,
    };
    const window = {
        CampusFixCommon: {
            getApiBaseUrl: () => "https://api.test",
            escapeHtml: (value) => value,
            resolveSafePhotoUrl: (value) => value,
            appUrl: (value) => value,
        },
        CampusFixSession: {
            apiFetch: async () => {
                apiCalls += 1;
                return response;
            },
            fetchCurrentSession() {},
            forceLogoutExpired() {},
            isRedirecting: () => false,
            logoutAndRedirect() {},
            scheduleIdleWarning() {},
        },
    };
    const document = {
        addEventListener() {},
        getElementById: (id) => elements[id] || null,
        activeElement: null,
    };
    const context = vm.createContext({
        window,
        document,
        console: { error() {} },
        alert: () => { alerts += 1; },
    });
    vm.runInContext(adminSource, context);
    return {
        context,
        apiCalls: () => apiCalls,
        alerts: () => alerts,
        alertProses,
        classes,
    };
}

test("client validation and backend 422 use the same red inline error style", async () => {
    const validationForm = setupAdminForm("   ");
    await validationForm.context.prosesPembaruanStatus({ preventDefault() {} });
    assert.equal(validationForm.apiCalls(), 0);
    assert.equal(validationForm.alerts(), 0);

    const backendDetail = "Alasan penolakan tidak valid.";
    const backendForm = setupAdminForm("Alasan", {
        status: 422,
        ok: false,
        json: async () => ({ detail: backendDetail }),
    });

    await backendForm.context.prosesPembaruanStatus({ preventDefault() {} });

    assert.equal(backendForm.apiCalls(), 1);
    assert.equal(validationForm.alertProses.textContent, "Alasan penolakan wajib diisi.");
    assert.equal(backendForm.alertProses.textContent, backendDetail);
    assert.equal(validationForm.alertProses.style, backendForm.alertProses.style);
    assert.match(validationForm.alertProses.style, /#FDECEA/);
    assert.match(validationForm.alertProses.style, /#B3261E/);
    assert.equal(validationForm.classes.has("d-none"), false);
    assert.equal(backendForm.classes.has("d-none"), false);
    assert.equal(backendForm.alerts(), 0);
});
