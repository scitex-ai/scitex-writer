// The Cite panel cites on click: a bibliography entry inserts \cite{key} at the
// editor cursor; a paper saved in Scholar for this project is first added to
// bibliography.bib (POST add-to-manuscript) and then cited with the returned key.
// Real CitationsPanel, real api client and a real DOM (jsdom); only the network
// is answered in-process with the endpoints' wire shapes
// (tests/.../test_scholar_cite_path.py pins the server side).
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");
const { JSDOM } = require("jsdom");

const DOM = `<!doctype html><html lang="en">
<head><meta name="writer-csrf-token" content="rendered-session-token"></head><body>
<div class="writer-app" data-app-mode="hub" data-api-base="/apps/writer/" data-project-id="alice/first-study">
  <div id="mount"></div>
</div></body></html>`;

const BIB_ENTRIES = {
  entries: [
    { citation_key: "student_1908", entry_type: "article", bibfile: "bibliography.bib", doi: null, title: "The probable error of a mean" },
  ],
  count: 1,
  scholar_entries: [
    { paper_id: "A1B2C3D4", doi: "10.1113/jphysiol.1910.sp001386", title: "The possible effects of the aggregation", authors: ["Archibald V. Hill"], year: 1910, venue: "J Physiol" },
  ],
};
BIB_ENTRIES.entries.push({
  citation_key: "doe_2020", entry_type: "article", bibfile: "bibliography.bib", doi: null, title: "Watering of Basil",
  authors: ["Jane Doe", "Karl Müller"], year: "2020", venue: "Window Sill Letters",
});
const STATUS = { scholar_importable: true, scholar_cli_on_path: true, library_available: true, project_collection: true, hosted: true };

function loadPanel({ lang = "en", mode = "hub" } = {}) {
  const page = DOM.replace('lang="en"', `lang="${lang}"`).replace('data-app-mode="hub"', `data-app-mode="${mode}"`);
  const dom = new JSDOM(page, { url: "http://testserver/apps/writer/?project=alice%2Ffirst-study" });
  const { document } = dom.window;
  const requests = [];
  const inserted = [];
  const globals = {
    document, window: dom.window, location: dom.window.location,
    URLSearchParams, URL, setTimeout, clearTimeout, console,
    async fetch(url, options = {}) {
      const pathname = new URL(url, "http://testserver").pathname;
      requests.push({ pathname, method: options.method || "GET", body: options.body });
      let body = {};
      if (pathname.endsWith("api/bib/entries")) body = BIB_ENTRIES;
      else if (pathname.endsWith("api/scholar/status")) body = STATUS;
      else if (pathname.endsWith("api/scholar/add-to-manuscript")) body = { ok: true, citation_key: "Hill1910", added: true };
      return { ok: true, status: 200, async json() { return body; } };
    },
  };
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
  const { CitationsPanel } = load("./citations-panel");
  const panel = new CitationsPanel({
    container: document.querySelector("#mount"),
    insertAtCursor: (snippet) => inserted.push(snippet),
  });
  return { dom, document, panel, requests, inserted };
}

const settle = () => new Promise((resolve) => setTimeout(resolve, 20));

test("clicking a bibliography entry inserts its cite at the cursor", async (t) => {
  const fixture = loadPanel();
  t.after(() => fixture.dom.window.close());
  await fixture.panel.render();
  fixture.document.querySelector('[data-citation-key="student_1908"]').click();
  assert.deepEqual(fixture.inserted, ["\\cite{student_1908}"]);
});

test("a paper saved in Scholar for this project is listed in the Cite panel", async (t) => {
  const fixture = loadPanel();
  t.after(() => fixture.dom.window.close());
  await fixture.panel.render();
  assert.ok(fixture.document.querySelector('[data-kind="scholar"][data-paper-id="A1B2C3D4"]'));
});

test("clicking a saved Scholar paper adds it to the bibliography, then cites its key", async (t) => {
  const fixture = loadPanel();
  t.after(() => fixture.dom.window.close());
  await fixture.panel.render();
  fixture.document.querySelector('[data-kind="scholar"][data-paper-id="A1B2C3D4"]').click();
  await settle();
  const add = fixture.requests.find((r) => r.pathname.endsWith("api/scholar/add-to-manuscript"));
  assert.deepEqual(
    { body: JSON.parse(add.body), inserted: fixture.inserted },
    { body: { paper_id: "A1B2C3D4" }, inserted: ["\\cite{Hill1910}"] },
  );
});

test("the panel never tells a hub user to run a command", async (t) => {
  const fixture = loadPanel();
  t.after(() => fixture.dom.window.close());
  await fixture.panel.render();
  fixture.document.querySelector('.citations-tab[data-tab="library"]').click();
  await settle();
  assert.doesNotMatch(fixture.document.querySelector("#mount").textContent, /scitex scholar|pip install|link-project-tree/);
});

test("a card says who wrote it, when and where, also without Scholar", async (t) => {
  const fixture = loadPanel();
  t.after(() => fixture.dom.window.close());
  await fixture.panel.render();
  const said = fixture.document.querySelector('[data-citation-key="doe_2020"] .citation-sub').textContent;
  assert.equal(said, "Jane Doe, Karl Müller · 2020 · Window Sill Letters");
});

test("the panel says that it is connected to Scholar", async (t) => {
  const fixture = loadPanel();
  t.after(() => fixture.dom.window.close());
  await fixture.panel.render();
  assert.equal(fixture.document.querySelector(".citations-scholar.is-connected").textContent, "Connected to Scholar");
});

/** The panel after a search that nothing matches. */
async function searchedInVain(t, options) {
  const fixture = loadPanel(options);
  t.after(() => fixture.dom.window.close());
  await fixture.panel.render();
  const input = fixture.document.querySelector(".citations-search");
  input.value = "Night shift & sleep";
  input.dispatchEvent(new fixture.dom.window.Event("input"));
  return fixture.document.querySelector(".citations-search-new");
}

for (const [lang, words] of [["en", "Search for a new paper"], ["ja", "新しい論文を検索"]]) {
  test(`when nothing matches there is a way to search for a new paper (${lang})`, async (t) => {
    const button = await searchedInVain(t, { lang });
    assert.equal(button?.textContent, words);
  });
}

test("the search for a new paper keeps the project and the words", async (t) => {
  const button = await searchedInVain(t);
  assert.equal(button?.getAttribute("href"), "/apps/scholar/?project=alice%2Ffirst-study&q=night+shift+%26+sleep");
});

test("no way to Scholar is offered where the host has none", async (t) => {
  const button = await searchedInVain(t, { mode: "standalone" });
  assert.equal(button, null);
});
