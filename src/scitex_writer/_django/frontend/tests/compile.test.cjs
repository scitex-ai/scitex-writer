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

function loadController(statusPayload, { respond = null, section = null } = {}) {
  const dom = new JSDOM(EDITOR_DOM, { url: "http://testserver/apps/writer/" });
  const { document } = dom.window;
  const requests = [];
  const globals = {
    document, window: dom.window, location: dom.window.location, localStorage: dom.window.localStorage,
    URLSearchParams, URL, setTimeout, clearTimeout, console, TypeError,
    async fetch(url, options) {
      requests.push(url);
      const pathname = new URL(url, "http://testserver").pathname;
      if (respond) return respond(pathname);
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
    getSection: () => section,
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

// --- section preview: a LaTeX failure is not a request failure ---------------

const SECTION = { path: "01_manuscript/contents/abstract.tex", content: "\\badmacro" };

// The /api/preview payload for a section whose LaTeX fails (handlers/preview.py).
const PREVIEW_LATEX_FAILURE = {
  success: false,
  section_path: SECTION.path,
  error: "Compilation failed with exit code 12",
  log: "! Undefined control sequence.",
  diagnostics: {
    status: { kind: "process", code: 12, message: "compile.sh exited 12" },
    report: { package: "scitex-writer", ok: false, checks: [], summary: "" },
    items: [{
      cause: "undefined-control-sequence", severity: "error",
      message: "Undefined control sequence \\badmacro", hint: "Define \\badmacro or remove it",
      context: "", file: SECTION.path, line: 1,
    }],
    log_path: null,
  },
  failure: {
    reason: "latex-error",
    title: "LaTeX reported errors",
    next_step: "Fix the first error listed in the log, then compile again",
    detail: "Compilation failed with exit code 12",
  },
};

function answer(status, body) {
  return { ok: status < 400, status, statusText: status === 403 ? "Forbidden" : "Error", async json() { return body; } };
}

async function automaticPreview(respond) {
  const fixture = loadController(null, { respond, section: SECTION });
  await fixture.controller.sectionChanged();
  return fixture;
}

test("a section whose LaTeX fails says LaTeX reported errors, not that the request failed", async (t) => {
  const fixture = await automaticPreview(() => answer(200, PREVIEW_LATEX_FAILURE));
  t.after(() => fixture.dom.window.close());
  const statusText = fixture.document.querySelector("#compile-status-text");
  assert.deepEqual(
    { text: statusText.textContent, reason: statusText.dataset.reason },
    { text: "LaTeX reported errors", reason: "latex-error" },
  );
});

test("a failed automatic preview leaves the log panel closed", async (t) => {
  const fixture = await automaticPreview(() => answer(200, PREVIEW_LATEX_FAILURE));
  t.after(() => fixture.dom.window.close());
  assert.equal(fixture.document.querySelector("#log-panel").classList.contains("u-hidden"), true);
});

test("a failed preview the user asked for opens the log with the located error", async (t) => {
  const fixture = loadController(null, { respond: () => answer(200, PREVIEW_LATEX_FAILURE), section: SECTION });
  t.after(() => fixture.dom.window.close());
  await fixture.controller.compile();
  const diagnostics = fixture.document.querySelector("#log-diagnostics").textContent;
  assert.deepEqual(
    {
      open: !fixture.document.querySelector("#log-panel").classList.contains("u-hidden"),
      names: /Undefined control sequence \\badmacro/.test(diagnostics),
      session: /session/i.test(diagnostics),
    },
    { open: true, names: true, session: false },
  );
});

test("only a refused identity tells the user they are signed out", async (t) => {
  const fixture = loadController(null, { respond: () => answer(403, {}), section: SECTION });
  t.after(() => fixture.dom.window.close());
  await fixture.controller.compile();
  assert.match(fixture.document.querySelector("#log-diagnostics").textContent, /signed out/);
});

test("a server error does not blame the session", async (t) => {
  const fixture = loadController(null, { respond: () => answer(500, {}), section: SECTION });
  t.after(() => fixture.dom.window.close());
  await fixture.controller.compile();
  const text = fixture.document.querySelector("#log-diagnostics").textContent;
  assert.deepEqual(
    { blamesSession: /signed out|session/i.test(text), retry: /Compile again in a moment/.test(text) },
    { blamesSession: false, retry: true },
  );
});

test("an unreachable server says so", async (t) => {
  const fixture = loadController(null, {
    respond: () => { throw new TypeError("Failed to fetch"); },
    section: SECTION,
  });
  t.after(() => fixture.dom.window.close());
  await fixture.controller.compile();
  assert.match(fixture.document.querySelector("#log-diagnostics").textContent, /could not be reached/);
});
