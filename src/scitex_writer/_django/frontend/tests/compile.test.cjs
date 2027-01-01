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

function loadController(statusPayload, { respond = null, section = null, lang = "en", mode = "hub", pdfs = [], docType = "manuscript" } = {}) {
  const dom = new JSDOM(EDITOR_DOM.replace('lang="en"', `lang="${lang}"`).replace('data-app-mode="hub"', `data-app-mode="${mode}"`), { url: "http://testserver/apps/writer/" });
  const { document } = dom.window;
  const requests = [];
  const bodies = [];
  const globals = {
    document, window: dom.window, location: dom.window.location, localStorage: dom.window.localStorage,
    URLSearchParams, URL, setTimeout, clearTimeout, console, TypeError,
    async fetch(url, options) {
      requests.push(options?.body ? `${url} ${options.body}` : url);
      if (options?.body) bodies.push(JSON.parse(options.body));
      const pathname = new URL(url, "http://testserver").pathname;
      if (respond) return respond(pathname, options);
      const body = pathname.endsWith("api/compile/status") ? statusPayload : { status: "started" };
      return { ok: true, status: 200, async json() { return body; } };
    },
  };
  globals.window.setTimeout = setTimeout;
  globals.window.clearTimeout = clearTimeout;
  globals.window.matchMedia = () => ({ matches: false });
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
  // The PDF pane: `pdfs` names the PDFs the server has; `shown` is what the pane ends up with.
  const pane = { shown: null, empty: null, broughtIntoView: 0 };
  const show = (name) => { pane.shown = pdfs.includes(name) ? name : null; return pane.shown !== null; };
  const pdf = {
    clear() { pane.shown = null; },
    setEmptyText(message, hint) { pane.empty = [message, hint]; },
    async load(name) { return show(name); },
    async loadPreview(name) { return show(name); },
  };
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
    showPdf: () => { pane.broughtIntoView += 1; },
    onOlder: (older) => { pane.older = older; },
    getSection: () => section,
    getDocType: () => docType,
    getLanguages: () => ["ja"],
  });
  return { dom, document, root, controller, requests, bodies, pane };
}

async function refusedFullCompile(statusPayload = REFUSED_STATUS) {
  return fullCompile(statusPayload);
}

async function fullCompile(statusPayload, options = {}) {
  const fixture = loadController(statusPayload, options);
  if (options.language) fixture.controller.showLanguage(options.language);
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

test("numbers in an older file: the Japanese page says that waiting does not help, and what does", async (t) => {
  const failure = { reason: "claims-in-old-file", title: "The numbers of this paper are kept in an older file", next_step: "Waiting does not help" };
  const fixture = await fullCompile({ ...REFUSED_STATUS, failure }, { lang: "ja" });
  t.after(() => fixture.dom.window.close());
  const said = fixture.document.querySelector("#log-diagnostics").textContent;
  assert.match(said, /待っても直りません.*scitex-writer claims migrate -p/);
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
  const headers = new Headers({ "Content-Type": "application/json" });
  const statusText = status === 403 ? "Forbidden" : "Error";
  return { ok: status < 400, status, statusText, headers, async json() { return body; } };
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
  await fixture.controller.remake();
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

test("who may only read is not told to sign in again", async (t) => {
  const refusal = { error: "Write access required", code: "only_reads" };
  const fixture = loadController(null, { respond: () => answer(403, refusal), section: SECTION });
  t.after(() => fixture.dom.window.close());
  await fixture.controller.compile();
  const text = fixture.document.querySelector("#log-diagnostics").textContent;
  assert.deepEqual([/signed out/.test(text), /ask the person who invited you/.test(text)], [false, true]);
});

const ONLY_READS = () => answer(403, { error: "Write access required", code: "only_reads" });

for (const [what, pdfs, shown, said] of [
  ["sees the whole paper as it was made last", ["manuscript"], "manuscript", "No PDF available."],
  ["without a PDF reads whom to ask", [], null, "No PDF available."],
])
  test(`who may only read and opens a section ${what}`, async (t) => {
    const fixture = loadController(null, { respond: ONLY_READS, section: SECTION, pdfs });
    t.after(() => fixture.dom.window.close());
    await fixture.controller.sectionChanged();
    const closed = fixture.document.querySelector("#log-panel").classList.contains("u-hidden");
    const asks = /ask the person who invited you/.test(fixture.pane.empty[1]);
    assert.deepEqual([fixture.pane.shown, fixture.pane.empty[0], asks, closed], [shown, said, true, true]);
  });

test("who may only read and asks for a PDF keeps the whole paper and is answered", async (t) => {
  const fixture = loadController(null, { respond: ONLY_READS, section: SECTION, pdfs: ["manuscript"] });
  t.after(() => fixture.dom.window.close());
  await fixture.controller.compile();
  const said = fixture.document.querySelector("#compile-status-text").textContent;
  assert.deepEqual([fixture.pane.shown, said], ["manuscript", "You can read this paper, but not make its PDF"]);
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

// --- our fault is not the author's, and green means whole --------------------

const OURS = {
  compiling: false,
  result: {
    success: false, reason: "engine-nonzero", error: "exit 126",
    diagnostics: {
      ...PREVIEW_LATEX_FAILURE.diagnostics,
      items: [{
        cause: "engine-failed", severity: "error", message: "compile.sh: Permission denied",
        hint: "server", context: "", file: null, line: null,
      }],
    },
  },
  failure: { reason: "engine-failed", title: "x", next_step: "y", detail: "", server_side: true },
  log: "compile.sh: Permission denied",
};

for (const [lang, title, saved] of [
  ["en", /our fault, not yours/, /it is saved/],
  ["ja", /原因は私たちのサーバーにあります/, /保存されています/],
]) {
  test(`an engine failure says that it is ours and the text is saved (${lang})`, async (t) => {
    const fixture = await fullCompile(OURS, { lang });
    t.after(() => fixture.dom.window.close());
    const text = fixture.document.querySelector("#log-diagnostics").textContent;
    assert.deepEqual([title.test(text), saved.test(text), /LaTeX/.test(text)], [true, true, false]);
  });
}

const lost = (item) => ({
  compiling: false,
  result: { success: true, diagnostics: { ...PREVIEW_LATEX_FAILURE.diagnostics, items: item ? [item] : [] } },
  failure: null, log: "",
});
const warning = (cause, message) => ({
  cause, message, severity: "warning", hint: "h", context: "", file: SECTION.path, line: 3,
});

for (const [what, item, lamp] of [
  ["a whole PDF", null, "lamp-ok"],
  ["a wide line", warning("overfull-only-warning", "Overfull"), "lamp-ok"],
  ["a lost letter", warning("missing-character", "Missing character: There is no 焼 (U+713C) in font x!"), "lamp-warning"],
  ["an undefined reference", warning("reference-undefined", "Reference `fig:a' on page 1 undefined"), "lamp-warning"],
  ["a missing citation", warning("citation-undefined", "Citation `x1' on page 1 undefined"), "lamp-warning"],
  ["a LaTeX error", { ...warning("unknown", "boom"), severity: "error" }, "lamp-warning"],
]) {
  test(`the light for ${what} is ${lamp}`, async (t) => {
    const fixture = await fullCompile(lost(item));
    t.after(() => fixture.dom.window.close());
    assert.equal(fixture.document.querySelector("#compile-lamp").className, `writer-lamp ${lamp}`);
  });
}

test("a lost letter is named with its place", async (t) => {
  const fixture = await fullCompile(lost(warning("missing-character", "Missing character: There is no 焼 (U+713C) in font x!")));
  t.after(() => fixture.dom.window.close());
  assert.match(
    fixture.document.querySelector("#log-diagnostics").textContent,
    /Abstract, line 3.*“焼”/s,
  );
});

test("a lost letter comes with what to write instead", async (t) => {
  const fixture = await fullCompile(lost(warning("missing-character", "Missing character: There is no ☆ (U+2606) in font x!")));
  t.after(() => fixture.dom.window.close());
  assert.match(
    fixture.document.querySelector("#log-diagnostics").textContent,
    /write its LaTeX command between dollar signs, such as \$\\star\$ for ☆/,
  );
});

test("a compile that took too long says in Japanese what to look for", async (t) => {
  const failure = { ...OURS.failure, reason: "timeout", server_side: false };
  const fixture = await fullCompile({ ...OURS, failure }, { lang: "ja" });
  t.after(() => fixture.dom.window.close());
  assert.match(fixture.document.querySelector("#log-diagnostics").textContent, /終わらない命令や図がないか/);
});

for (const [mode, lang, words] of [
  ["standalone", "en", /Install the packages fonts-noto-cjk, texlive-xetex/],
  ["standalone", "ja", /パッケージ fonts-noto-cjk、texlive-xetex/],
  ["hub", "ja", /私たちが入れますので、下の「問題を知らせる」/],
]) {
  test(`a machine without the letters says what to do (${mode}, ${lang})`, async (t) => {
    const reason = "letters-not-installed";
    const refused = {
      compiling: false, log: "",
      result: { success: false, reason, error: "x" },
      failure: { reason, title: "T", next_step: "N", detail: "" },
    };
    const fixture = await fullCompile(refused, { lang, mode });
    t.after(() => fixture.dom.window.close());
    assert.match(fixture.document.querySelector("#log-diagnostics").textContent, words);
  });
}

const NO_FONT = [
  ["hub", "en", "脳", /This server has no font that can show “脳”\. Your paper is not wrong\. Please tell us/],
  ["hub", "ja", "脳", /「脳」を表示できる書体がサーバーにありません。論文の間違いではありません。「詳細」の「問題を知らせる」からお知らせください。/],
  ["standalone", "en", "脳", /not wrong\. Install a font that has it on this computer \(package fonts-noto-cjk\)/],
  ["standalone", "ja", "脳", /間違いではありません。この文字のある書体（パッケージ fonts-noto-cjk）をこのパソコンに入れて/],
  ["standalone", "en", "ก", /Install a font that has it on this computer, then/],
  ["hub", "en", "한", /no font that can show “한”/],
  ["hub", "en", "𠮷", /no font that can show “𠮷”/],
  ["hub", "en", "ρ", /“ρ” is not in the PDF: write its LaTeX command/],
  ["hub", "ja", "①", /LaTeXの命令を「\$」ではさんで/],
];
for (const [mode, lang, letter, words] of NO_FONT) {
  test(`a lost ${letter} says what is true and possible (${mode}, ${lang})`, async (t) => {
    const item = warning("missing-character", `Missing character: There is no ${letter} (U+0) in font x!`);
    const fixture = await fullCompile(lost(item), { lang, mode });
    t.after(() => fixture.dom.window.close());
    assert.match(fixture.document.querySelector("#log-diagnostics").textContent, words);
  });
}

for (const [letter, corrected] of [["脳", false], ["☆", true]]) {
  test(`the line beside the light asks to correct the text for ${letter}: ${corrected}`, async (t) => {
    const item = warning("missing-character", `Missing character: There is no ${letter} (U+0) in font x!`);
    const fixture = await fullCompile(lost(item));
    t.after(() => fixture.dom.window.close());
    assert.equal(/correct/i.test(fixture.document.querySelector("#compile-status-text").title), corrected);
  });
}

test("a server error says that it is our fault", async (t) => {
  const fixture = loadController(null, { respond: () => answer(500, {}), section: SECTION });
  t.after(() => fixture.dom.window.close());
  await fixture.controller.compile();
  assert.match(fixture.document.querySelector("#compile-status-text").textContent, /our fault/);
});

// --- compiling turned off on the server --------------------------------------

const TURNED_OFF_FAILURE = {
  reason: "turned-off",
  title: "Compiling is turned off on this server for now",
  next_step: "Your files are unchanged, and you can go on writing",
  detail: "Compiling is temporarily turned off on this server. Your files are unchanged.",
};

/** The page when `api/project-info` said that compiling is turned off. */
async function turnedOffPage(options = {}) {
  const fixture = loadController(null, {
    section: SECTION,
    respond: () => answer(200, { success: false, section_path: SECTION.path }),
    ...options,
  });
  fixture.controller.turnOff();
  fixture.controller.sectionPending();
  await fixture.controller.sectionChanged();
  return fixture;
}

function toolbarNotice(fixture) {
  const line = fixture.document.querySelector("#compile-status-text");
  return {
    text: line.textContent,
    hidden: line.classList.contains("u-hidden"),
    neutral: line.classList.contains("compile-status-notice"),
    lamp: fixture.document.querySelector("#compile-lamp").className,
  };
}

for (const [lang, title, nextStep] of [
  ["en", "Compiling is turned off on this server for now", "Your files are unchanged, and you can go on writing"],
  ["ja", "このサーバーでは、いま PDF の作成を止めています", "ファイルはそのままです。原稿は続けて書けます"],
]) {
  test(`turned off: the toolbar shows a neutral notice (${lang})`, async (t) => {
    const fixture = await turnedOffPage({ lang });
    t.after(() => fixture.dom.window.close());
    assert.deepEqual(toolbarNotice(fixture), {
      text: title, hidden: false, neutral: true, lamp: "writer-lamp lamp-idle",
    });
  });

  test(`turned off: the empty PDF pane says it (${lang})`, async (t) => {
    const fixture = await turnedOffPage({ lang });
    t.after(() => fixture.dom.window.close());
    assert.deepEqual([...fixture.pane.empty], [title, nextStep]);
  });

  test(`turned off: Compile and the mode choice are disabled, with the notice as tooltip (${lang})`, async (t) => {
    const fixture = await turnedOffPage({ lang });
    t.after(() => fixture.dom.window.close());
    const controls = ["#btn-compile", "#compile-mode-select"].map((id) => fixture.document.querySelector(id));
    assert.deepEqual(
      controls.map((control) => [control.disabled, control.title]),
      [[true, `${title}\n${nextStep}`], [true, `${title}\n${nextStep}`]],
    );
  });
}

test("turned off: opening a section, Compile and its shortcut ask for no compile", async (t) => {
  const fixture = await turnedOffPage();
  t.after(() => fixture.dom.window.close());
  await fixture.controller.compile();
  fixture.dom.window.dispatchEvent(
    new fixture.dom.window.KeyboardEvent("keydown", { key: "B", ctrlKey: true, shiftKey: true }),
  );
  await new Promise((resolve) => setTimeout(resolve, 20));
  assert.deepEqual(
    fixture.requests.filter((request) => !request.includes('"existing_only":true')),
    [],
  );
});

test("turned off: the document's earlier PDF is still shown", async (t) => {
  const fixture = await turnedOffPage({ pdfs: ["manuscript"] });
  t.after(() => fixture.dom.window.close());
  assert.deepEqual([fixture.pane.shown, fixture.controller.isSectionPreview], ["manuscript", false]);
});

test("turned off: the section's earlier preview is shown first", async (t) => {
  const fixture = await turnedOffPage({
    pdfs: ["manuscript", "abc"],
    respond: () => answer(200, { success: true, preview_id: "abc", section_path: SECTION.path }),
  });
  t.after(() => fixture.dom.window.close());
  assert.deepEqual([fixture.pane.shown, fixture.controller.isSectionPreview], ["abc", true]);
});

test("a preview refused because compiling is turned off becomes the notice, not a failure", async (t) => {
  const fixture = await automaticPreview((_path, options) => answer(200, JSON.parse(options.body).existing_only
    ? { success: false, section_path: SECTION.path }
    : { success: false, section_path: SECTION.path, failure: TURNED_OFF_FAILURE }));
  t.after(() => fixture.dom.window.close());
  assert.deepEqual(toolbarNotice(fixture), {
    text: TURNED_OFF_FAILURE.title, hidden: false, neutral: true, lamp: "writer-lamp lamp-idle",
  });
});

test("a full compile refused because compiling is turned off leaves the log closed", async (t) => {
  const fixture = await refusedFullCompile({
    compiling: false,
    result: { success: false, reason: "turned-off", error: TURNED_OFF_FAILURE.detail },
    failure: TURNED_OFF_FAILURE,
    log: TURNED_OFF_FAILURE.detail,
  });
  t.after(() => fixture.dom.window.close());
  assert.deepEqual(
    { ...toolbarNotice(fixture), logClosed: fixture.document.querySelector("#log-panel").classList.contains("u-hidden") },
    { text: TURNED_OFF_FAILURE.title, hidden: false, neutral: true, lamp: "writer-lamp lamp-idle", logClosed: true },
  );
});

// --- a server that makes PDFs in separate places, a few at a time -------------

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function openedSection(respond, options = {}) {
  const fixture = loadController(null, { respond, section: SECTION, ...options });
  await fixture.controller.sectionChanged();
  return fixture;
}

for (const [lang, place, text, behind_own = false, coming_back = false] of [
  ["en", 1, "Getting ready to make your PDF. It starts shortly", false, true],
  ["ja", 1, "PDF を作る準備をしています。まもなく始まります", false, true],
  ["ja", 2, "PDF を作る順番を待っています（2 番目）", false, true],
  ["en", 2, "Your other PDF is made first, then this one", true],
  ["ja", 2, "先に頼んだ PDF を作っています。次にこの PDF を作ります", true],
  ["en", 1, "Waiting to make the PDF: you are next"],
  ["en", 3, "Waiting to make the PDF: you are number 3 in the queue"],
  ["ja", 1, "PDF を作る順番を待っています（次です）"],
  ["ja", 3, "PDF を作る順番を待っています（3 番目）"],
]) {
  test(`waiting: the toolbar says the place in the queue (${lang}, ${place}${behind_own ? ", own" : ""}${coming_back ? ", coming back" : ""})`, async (t) => {
    const status = { compiling: true, result: null, log: "", queue: { place, waiting: 3, behind_own, coming_back } };
    const fixture = loadController(status, { lang });
    // Ends the polling, which would keep Node alive.
    t.after(() => { status.compiling = false; });
    const select = fixture.root.querySelector("#compile-mode-select");
    select.value = "full";
    select.dispatchEvent(new fixture.dom.window.Event("change"));
    await fixture.controller.compile();
    await wait(600);
    assert.deepEqual(toolbarNotice(fixture), {
      text, hidden: false, neutral: true, lamp: "writer-lamp lamp-compiling",
    });
  });
}

test("waiting: the line goes when the paper's turn has come", async (t) => {
  const answers = [{ place: 1, waiting: 1 }, null];
  let compiling = true;
  const fixture = loadController(null, {
    respond: (path) => answer(200, path.endsWith("status")
      ? { compiling, result: null, log: "", queue: answers.length > 1 ? answers.shift() : answers[0] }
      : { status: "started" }),
  });
  t.after(() => { compiling = false; });
  const select = fixture.root.querySelector("#compile-mode-select");
  select.value = "full";
  select.dispatchEvent(new fixture.dom.window.Event("change"));
  await fixture.controller.compile();
  await wait(1500);
  assert.equal(toolbarNotice(fixture).hidden, true);
});

const BUSY = {
  success: false, section_path: SECTION.path, error: "busy",
  failure: { reason: "server-busy", title: "Many people are making PDFs right now", next_step: "try again", detail: "" },
};

test("a preview whose turn did not come is asked for again until it is made", async (t) => {
  const answers = [BUSY, BUSY, { success: true, preview_id: "abc", section_path: SECTION.path }];
  const fixture = await openedSection((path) => answer(200, path.endsWith("status") ? {} : answers.shift()), { pdfs: ["abc"] });
  t.after(() => fixture.dom.window.close());
  assert.deepEqual([fixture.pane.shown, answers.length], ["abc", 0]);
});

const DOWN = {
  success: false, section_path: SECTION.path, error: "down",
  failure: { reason: "compile-place-down", title: "PDFs cannot be made at the moment", next_step: "later", detail: "" },
};

test("a preview that cannot be made is tried once more by itself", async (t) => {
  const answers = [DOWN, { success: true, preview_id: "abc", section_path: SECTION.path }];
  const fixture = await openedSection((path) => answer(200, path.endsWith("status") ? {} : answers.shift()), { pdfs: ["abc"] });
  t.after(() => fixture.dom.window.close());
  assert.deepEqual([fixture.pane.shown, answers.length], ["abc", 0]);
});

test("a preview that cannot be made twice says so", async (t) => {
  const fixture = await openedSection((path) => answer(200, path.endsWith("status") ? {} : DOWN));
  t.after(() => fixture.dom.window.close());
  assert.deepEqual(
    [toolbarNotice(fixture).text, fixture.requests.filter((request) => request.includes("api/preview")).length],
    [DOWN.failure.title, 2],
  );
});

test("a preview nobody could make ends with the reason, not without end", async (t) => {
  const fixture = await openedSection((path) => answer(200, path.endsWith("status") ? {} : BUSY));
  t.after(() => fixture.dom.window.close());
  assert.deepEqual(
    [toolbarNotice(fixture).text, fixture.requests.filter((request) => request.includes("api/preview")).length],
    [BUSY.failure.title, 15],
  );
});

for (const [lang, title] of [
  ["en", "PDFs cannot be made at the moment"],
  ["ja", "いま、PDF を作れません"],
]) {
  test(`a server without a place says so, as a failure of its own (${lang})`, async (t) => {
    const failure = {
      reason: "compile-place-down", title: "PDFs cannot be made at the moment",
      next_step: "This is our fault, not your text's", detail: "",
    };
    const fixture = await openedSection(
      () => answer(200, { success: false, section_path: SECTION.path, error: "down", failure }), { lang });
    t.after(() => fixture.dom.window.close());
    assert.deepEqual(toolbarNotice(fixture), { text: title, hidden: false, neutral: false, lamp: "writer-lamp lamp-error" });
  });
}

/** Writer opened again: `whole` says whether the server has a whole PDF. */
async function openedAgain(whole, { off = false } = {}) {
  const pdfs = whole ? ["manuscript", "title-page"] : ["title-page"];
  const fixture = loadController(null, {
    respond: () => answer(200, { success: true, preview_id: "title-page", section_path: SECTION.path }),
    section: SECTION, pdfs,
  });
  if (off) fixture.controller.turnOff();
  if (whole) fixture.controller.openWithWholePaper();
  fixture.controller.sectionPending();
  await fixture.controller.sectionChanged();
  return fixture;
}

for (const [name, whole, options, shown] of [
  ["the whole paper made before, not the title page", true, {}, "manuscript"],
  ["the whole paper where compiling is turned off", true, { off: true }, "manuscript"],
  ["the preview of the section when no whole paper was made", false, {}, "title-page"],
]) {
  test(`opening Writer again shows ${name}`, async (t) => {
    const fixture = await openedAgain(whole, options);
    t.after(() => fixture.dom.window.close());
    assert.equal(fixture.pane.shown, shown);
  });
}

test("opening Writer again with the whole paper leaves the section chosen", async (t) => {
  const fixture = await openedAgain(true);
  t.after(() => fixture.dom.window.close());
  assert.equal(fixture.root.querySelector("#compile-mode-select").value, "preview");
});

// ------------------------------------------------ a translation is not compiled

const TRANSLATED = { path: "languages/ja/01_manuscript/contents/introduction.tex", content: "\u5ddd" };

const JAPANESE = "manuscript.ja";

function whileTranslated(options = {}) {
  const fixture = loadController({}, { section: TRANSLATED, pdfs: ["manuscript", JAPANESE], ...options });
  fixture.controller.showLanguage("ja");
  return fixture;
}

test("the whole paper is made in the language of the text shown", async () => {
  const { controller, bodies } = whileTranslated();
  controller.chooseWhole(true);
  await controller.compile();
  assert.deepEqual([bodies[0].doc_type, bodies[0].language], ["manuscript", "ja"]);
});

test("the original is made without a language", async () => {
  const { controller, bodies } = loadController({}, { section: TRANSLATED });
  controller.chooseWhole(true);
  await controller.compile();
  assert.equal("language" in bodies[0], false);
});

test("a translated section has its own preview", async () => {
  const { controller, bodies } = whileTranslated();
  await controller.sectionChanged();
  assert.equal(bodies[0].section_path, TRANSLATED.path);
});

test("the pane shows the paper in the language of the text", async () => {
  const { controller, pane } = whileTranslated();
  controller.chooseWhole(true);
  await controller.sectionChanged();
  assert.equal(pane.shown, JAPANESE);
});

test("back in the original the pane shows the original", async () => {
  const { controller, pane } = whileTranslated();
  controller.chooseWhole(true);
  controller.showLanguage("");
  await controller.sectionChanged();
  assert.equal(pane.shown, "manuscript");
});

test("the answer to the reviewers has one language", () => {
  const { controller } = whileTranslated({ docType: "revision" });
  assert.equal(controller.paperName, "revision");
});

test("Compile stays on while a translation is shown", () => {
  const { root } = whileTranslated();
  assert.equal(root.querySelector("#btn-compile").disabled, false);
});

// --- Compile makes the whole paper ------------------------------------------

const WHOLE_PAPER = {
  compiling: false, failure: null, log: "",
  result: { success: true, diagnostics: { ...PREVIEW_LATEX_FAILURE.diagnostics, items: [] } },
};

/** A section is shown, then the person chooses the whole paper and presses Compile. */
async function compiledFromASection(status, pdfs, lang = "en") {
  const fixture = loadController(null, {
    respond: (pathname) => answer(200, pathname.endsWith("api/preview")
      ? { success: true, preview_id: "section", section_path: SECTION.path }
      : status),
    section: SECTION, lang, pdfs: ["section", ...pdfs],
  });
  await fixture.controller.sectionChanged();
  fixture.controller.chooseWhole(true);
  await fixture.controller.compile();
  await new Promise((resolve) => setTimeout(resolve, 700));
  return fixture;
}

test("Compile shows the whole paper when a section was shown before", async (t) => {
  const fixture = await compiledFromASection(WHOLE_PAPER, ["manuscript"]);
  t.after(() => fixture.dom.window.close());
  assert.equal(fixture.pane.shown, "manuscript");
});

test("after Compile the choice beside the button says that the whole paper is shown", async (t) => {
  const fixture = await compiledFromASection(WHOLE_PAPER, ["manuscript"]);
  t.after(() => fixture.dom.window.close());
  assert.equal(fixture.root.querySelector("#compile-mode-select").value, "full");
});

test("Compile brings the PDF into view", async (t) => {
  const fixture = await compiledFromASection(WHOLE_PAPER, ["manuscript"]);
  t.after(() => fixture.dom.window.close());
  assert.equal(fixture.pane.broughtIntoView, 1);
});

for (const [lang, words] of [["en", "The PDF is ready"], ["ja", "PDFができました"]]) {
  test(`a message says when the PDF is ready (${lang})`, async (t) => {
    const fixture = await compiledFromASection(WHOLE_PAPER, ["manuscript"], lang);
    t.after(() => fixture.dom.window.close());
    assert.equal(fixture.document.querySelector("#compile-status-text").textContent, words);
  });
}

test("a paper that could not be made is not called ready", async (t) => {
  const fixture = await compiledFromASection(REFUSED_STATUS, []);
  t.after(() => fixture.dom.window.close());
  assert.doesNotMatch(fixture.document.querySelector("#compile-status-text").textContent, /ready/);
});

// --- a page older than the text ---------------------------------------------

test("after a change is saved the whole PDF is called older", async (t) => {
  const fixture = await compiledFromASection(WHOLE_PAPER, ["manuscript"]);
  t.after(() => fixture.dom.window.close());
  fixture.controller.textSaved();
  assert.equal(fixture.pane.older, true);
});

test("the ready message goes when the PDF is older than the text", async (t) => {
  const fixture = await compiledFromASection(WHOLE_PAPER, ["manuscript"]);
  t.after(() => fixture.dom.window.close());
  fixture.controller.textSaved();
  assert.equal(fixture.document.querySelector("#compile-status-text").textContent, "");
});

test("a PDF just made is not called older", async (t) => {
  const fixture = await compiledFromASection(WHOLE_PAPER, ["manuscript"]);
  t.after(() => fixture.dom.window.close());
  assert.equal(fixture.pane.older, false);
});

test("the preview of a section is called older when its text was changed and saved", async (t) => {
  const section = { ...SECTION };
  const fixture = loadController(null, {
    respond: () => answer(200, { success: true, preview_id: "section", section_path: section.path }),
    section, pdfs: ["section"],
  });
  t.after(() => fixture.dom.window.close());
  await fixture.controller.sectionChanged();
  section.content += " One more sentence.";
  fixture.controller.textSaved();
  assert.equal(fixture.pane.older, true);
});

test("without a PDF nothing is called older", async (t) => {
  const fixture = await compiledFromASection(REFUSED_STATUS, []);
  t.after(() => fixture.dom.window.close());
  fixture.controller.textSaved();
  assert.equal(fixture.pane.older, false);
});

test("a text saved while the PDF is made is not in it", async (t) => {
  const fixture = loadController(null, {
    respond: () => answer(200, WHOLE_PAPER), section: SECTION, pdfs: ["manuscript"],
  });
  t.after(() => fixture.dom.window.close());
  fixture.controller.chooseWhole(true);
  await fixture.controller.compile();
  fixture.controller.textSaved();
  await new Promise((resolve) => setTimeout(resolve, 700));
  assert.equal(fixture.pane.older, true);
});

// --- a translation has its own PDF ---------------------------------------

const DONE = { compiling: false, result: { success: true }, log: "ok" };
const asked = (fixture) => {
  const request = fixture.requests.find((r) => /api\/compile(\?\S*)? \{/.test(r));
  return JSON.parse(request.slice(request.indexOf(" ") + 1));
};

for (const [docType, language, sent, shown] of [
  ["manuscript", "", undefined, "manuscript"],
  ["manuscript", "ja", "ja", "manuscript.ja"],
  ["revision", "ja", undefined, "revision"],
]) {
  test(`Compile makes and shows ${shown} (${docType}, "${language}")`, async (t) => {
    const fixture = await fullCompile(DONE, { docType, language, pdfs: [shown] });
    t.after(() => fixture.dom.window.close());
    const request = asked(fixture);
    assert.deepEqual([request.doc_type, request.language, fixture.pane.shown], [docType, sent, shown]);
  });
}

for (const [language, path, older] of [
  ["ja", "languages/ja/01_manuscript/contents/a.tex", true],
  ["", "languages/ja/01_manuscript/contents/a.tex", false],
  ["ja", "01_manuscript/contents/a.tex", true],
  ["ja", "00_shared/title.tex", true],
]) {
  test(`after a save of ${path} the PDF shown for "${language}" is ${older ? "older" : "as it was"}`, async (t) => {
    const options = { language, section: { path, content: "a" }, pdfs: ["manuscript", "manuscript.ja"] };
    const fixture = await fullCompile(DONE, options);
    t.after(() => fixture.dom.window.close());
    fixture.controller.textSaved();
    assert.equal(fixture.pane.older, older);
  });
}

// --- the whole paper is made by itself when it is chosen ------------------

/** The whole paper is chosen where the server makes it by itself; its PDF of before is there. */
async function chosenWhole(started, status = DONE, { savedBefore = true } = {}) {
  const fixture = loadController(null, {
    respond: (path) => answer(200, path.endsWith("api/compile/status") ? status : started),
    section: SECTION, pdfs: ["manuscript"],
  });
  fixture.controller.byItself = true;
  if (savedBefore) fixture.controller.textSaved();
  fixture.controller.chooseWhole(true);
  await new Promise((resolve) => setTimeout(resolve, 700));
  return fixture;
}

test("choosing the whole paper asks for its PDF by itself", async (t) => {
  const fixture = await chosenWhole({ status: "started" });
  t.after(() => fixture.dom.window.close());
  assert.equal(asked(fixture).by_itself, true);
});

test("a PDF made by itself is not brought into view", async (t) => {
  const fixture = await chosenWhole({ status: "started" });
  t.after(() => fixture.dom.window.close());
  assert.equal(fixture.pane.broughtIntoView, 0);
});

for (const [name, started, status, older] of [
  ["was made", { status: "started" }, DONE, false],
  ["failed", { status: "started" }, REFUSED_STATUS, true],
  ["was called off", { status: "started" }, { compiling: false, result: { success: false }, called_off: true, log: "" }, true],
  ["was begun by another page", { status: "running" }, DONE, true],
  ["is not made here", { status: "off" }, DONE, true],
]) {
  test(`after a change, when the PDF by itself ${name}, the one shown is ${older ? "called older" : "not called older"}`, async (t) => {
    const fixture = await chosenWhole(started, status);
    t.after(() => fixture.dom.window.close());
    assert.equal(fixture.pane.older, older);
  });
}

test("the button takes the place of a PDF made by itself, and a failure leaves it older", async (t) => {
  const fixture = loadController(REFUSED_STATUS, { section: SECTION, pdfs: ["manuscript"] });
  t.after(() => fixture.dom.window.close());
  fixture.controller.byItself = true;
  fixture.controller.textSaved();
  fixture.controller.chooseWhole(true);
  await new Promise((resolve) => setTimeout(resolve, 50));
  await fixture.controller.compile();
  await new Promise((resolve) => setTimeout(resolve, 700));
  assert.equal(fixture.pane.older, true);
});

test("an old question that fails after the button was pressed leaves the button's run alone", async (t) => {
  let fail, questions = 0, posts = 0;
  const fixture = loadController(null, { section: SECTION, pdfs: ["manuscript"], respond: (path) => {
    if (!path.endsWith("status")) { posts += 1; return answer(200, { status: "started" }); }
    questions += 1;
    if (questions === 1) return new Promise((_, no) => { fail = () => no(new TypeError("network")); });
    return answer(200, questions < 4 ? { compiling: true, log: "" } : DONE);
  }});
  t.after(() => fixture.dom.window.close());
  const c = fixture.controller; c.byItself = true; c.textSaved(); c.chooseWhole(true);
  await new Promise((r) => setTimeout(r, 550));
  await c.compile(); fail();
  await new Promise((r) => setTimeout(r, 50));
  const lamp = fixture.document.querySelector("#compile-lamp").className;
  await new Promise((r) => setTimeout(r, 2600));
  assert.deepEqual({ posts, lamp, older: fixture.pane.older }, { posts: 2, lamp: "writer-lamp lamp-compiling", older: false });
});

const pressedWhile = async (t, code, times) => {
  let posts = 0;
  const fixture = loadController(null, { section: SECTION, pdfs: ["manuscript"], respond: (path) => {
    if (path.endsWith("status")) return answer(200, DONE);
    posts += 1;
    return posts <= times ? answer(409, { error: "Compilation already in progress", code }) : answer(200, { status: "started" });
  }});
  t.after(() => fixture.dom.window.close());
  const select = fixture.root.querySelector("#compile-mode-select");
  select.value = "full";
  select.dispatchEvent(new fixture.dom.window.Event("change"));
  await fixture.controller.compile();
  await new Promise((resolve) => setTimeout(resolve, 700));
  return { posts, lamp: fixture.document.querySelector("#compile-lamp").className };
};

test("the button asks again while a PDF made by itself is still ending", async (t) => {
  assert.deepEqual(await pressedWhile(t, "making_way", 2), { posts: 3, lamp: "writer-lamp lamp-ok" });
});

test("a PDF somebody else is making is said at once", async (t) => {
  assert.deepEqual(await pressedWhile(t, undefined, 9), { posts: 1, lamp: "writer-lamp lamp-error" });
});
