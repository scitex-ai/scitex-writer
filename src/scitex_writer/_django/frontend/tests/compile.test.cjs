// A refused or failed full compile must explain itself in the page: the
// server's worded reason stays visible beside the lamp (after the log panel is
// closed) and heads the log panel with its next step. Real CompileController,
// real diagnostics renderer, real api client and a real DOM (jsdom); only the
// network is answered in-process with the status endpoint's wire shape.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");
const { JSDOM } = require("jsdom");

const EDITOR_DOM = `<!doctype html><html lang="en">
<head><meta name="writer-csrf-token" content="rendered-session-token"></head><body>
<div class="writer-app" data-app-mode="hub" data-api-base="/apps/writer/" data-project-id="alice/alpha">
  <span id="compile-lamp" class="writer-lamp lamp-idle"></span>
  <select id="compile-mode-select"><option value="preview" selected>Draft</option><option value="full">Full</option></select>
  <button id="btn-compile"></button><button id="btn-toggle-log"></button>
  <div id="log-panel" class="u-hidden"><span id="log-title"></span>
    <button id="btn-toggle-full-log"></button><button id="btn-close-log"></button>
    <div id="log-diagnostics" class="u-hidden"></div><pre id="log-content"></pre>
  </div>
</div></body></html>`;

const CLAIMS_DETAIL =
  "RuntimeError: Failed to render claims_rendered.tex: scitex-clew claim store is unreachable";

// The /api/compile/status payload after a claims-render refusal, in the shape
// handle_compile_status returns (tests/.../test_compile.py pins the server side).
const REFUSED_STATUS = {
  compiling: false,
  result: { success: false, reason: "claims-render-failed", error: CLAIMS_DETAIL },
  failure: {
    reason: "claims-render-failed",
    title: "Claims could not be rendered",
    next_step: "Try again in a few minutes and contact support if it persists",
    detail: CLAIMS_DETAIL,
  },
  log: CLAIMS_DETAIL,
};

function loadController(statusPayload) {
  const dom = new JSDOM(EDITOR_DOM, { url: "http://testserver/apps/writer/" });
  const { document } = dom.window;
  const requests = [];
  const globals = {
    document, window: dom.window, location: dom.window.location, localStorage: dom.window.localStorage,
    URLSearchParams, URL, setTimeout, clearTimeout, console,
    async fetch(url, options) {
      requests.push(url);
      const pathname = new URL(url, "http://testserver").pathname;
      const body = pathname.endsWith("api/compile/status") ? statusPayload : { status: "started" };
      return { ok: true, status: 200, async json() { return body; } };
    },
  };
  globals.window.setTimeout = setTimeout;
  globals.window.clearTimeout = clearTimeout;
  const modules = new Map();
  function load(name) {
    if (!/^\.\/[\w-]+$/.test(name)) throw new Error(`Unexpected module: ${name}`);
    if (modules.has(name)) return modules.get(name).exports;
    const module = { exports: {} };
    modules.set(name, module);
    const source = fs.readFileSync(path.join(__dirname, "../src", `${name.slice(2)}.ts`), "utf8");
    const compiled = ts.transpileModule(source, {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
    }).outputText;
    vm.runInNewContext(compiled, { ...globals, module, exports: module.exports, require: load });
    return module.exports;
  }
  const root = document.querySelector(".writer-app");
  const pdf = { clear() {}, async load() { return false; }, async loadPreview() { return false; } };
  const { CompileController } = load("./compile");
  const controller = new CompileController({
    lamp: root.querySelector("#compile-lamp"),
    logContent: root.querySelector("#log-content"),
    logPanel: root.querySelector("#log-panel"),
    logTitle: root.querySelector("#log-title"),
    diagnosticsContent: root.querySelector("#log-diagnostics"),
    fullLogToggleBtn: root.querySelector("#btn-toggle-full-log"),
    toggleLogBtn: root.querySelector("#btn-toggle-log"),
    closeLogBtn: root.querySelector("#btn-close-log"),
    compileBtn: root.querySelector("#btn-compile"),
    modeToggleBtn: null,
    modeSelect: root.querySelector("#compile-mode-select"),
    pdf,
    getSection: () => null,
    getDocType: () => "manuscript",
  });
  return { dom, document, root, controller, requests };
}

async function refusedFullCompile(statusPayload = REFUSED_STATUS) {
  const fixture = loadController(statusPayload);
  const select = fixture.root.querySelector("#compile-mode-select");
  select.value = "full";
  select.dispatchEvent(new fixture.dom.window.Event("change"));
  await fixture.controller.compile();
  // The controller polls the status endpoint 400 ms after the POST.
  await new Promise((resolve) => setTimeout(resolve, 700));
  return fixture;
}

test("a refused compile shows its reason beside the lamp after the log is closed", async (t) => {
  const fixture = await refusedFullCompile();
  t.after(() => fixture.dom.window.close());
  fixture.document.querySelector("#btn-close-log").click();
  const statusText = fixture.document.querySelector("#compile-status-text");
  assert.deepEqual(
    { text: statusText.textContent, hidden: statusText.classList.contains("u-hidden"), reason: statusText.dataset.reason },
    { text: "Claims could not be rendered", hidden: false, reason: "claims-render-failed" },
  );
});

test("a refused compile heads the log panel with the reason and the next step", async (t) => {
  const fixture = await refusedFullCompile();
  t.after(() => fixture.dom.window.close());
  const panel = fixture.document.querySelector("#log-panel");
  const diagnostics = fixture.document.querySelector("#log-diagnostics");
  assert.equal(panel.classList.contains("u-hidden"), false);
  assert.match(diagnostics.textContent, /Compilation failed: Claims could not be rendered/);
  assert.match(diagnostics.textContent, /Next step: Try again in a few minutes/);
});

test("the log carries the refusal detail", async (t) => {
  const fixture = await refusedFullCompile();
  t.after(() => fixture.dom.window.close());
  assert.equal(fixture.document.querySelector("#log-content").textContent, CLAIMS_DETAIL);
});

test("clicking the status line reopens the log panel", async (t) => {
  const fixture = await refusedFullCompile();
  t.after(() => fixture.dom.window.close());
  fixture.document.querySelector("#btn-close-log").click();
  fixture.document.querySelector("#compile-status-text").click();
  assert.equal(fixture.document.querySelector("#log-panel").classList.contains("u-hidden"), false);
});

test("a failure from a server that sends no worded reason still says the compile failed", async (t) => {
  const legacy = { compiling: false, result: { success: false, error: "boom" }, log: "" };
  const fixture = await refusedFullCompile(legacy);
  t.after(() => fixture.dom.window.close());
  assert.deepEqual(
    {
      status: fixture.document.querySelector("#compile-status-text").textContent,
      log: fixture.document.querySelector("#log-content").textContent,
    },
    { status: "Compilation failed", log: "boom" },
  );
});
