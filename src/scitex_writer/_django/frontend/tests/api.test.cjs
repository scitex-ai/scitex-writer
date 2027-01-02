const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/api.ts"), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;
const pageWordSource = fs.readFileSync(path.join(__dirname, "../src/page-word.ts"), "utf8");
const compiledPageWord = ts.transpileModule(pageWordSource, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;

function runApi(context) {
  context.require = (name) => {
    assert.equal(name, "./page-word");
    const page = { exports: {}, crypto: context.crypto };
    vm.runInNewContext(compiledPageWord, page);
    return page.exports;
  };
  vm.runInNewContext(compiled, context);
}

function client(mode, token = "rendered-session-token", projectId = "alice/alpha", apiBase = "/plugin/writer/") {
  const requests = [];
  const context = {
    exports: {},
    URL,
    URLSearchParams,
    crypto,
    window: { location: { href: "https://writer.example/plugin/writer/" } },
    document: {
      querySelector(selector) {
        if (selector === ".writer-app") return { dataset: {
          appMode: mode, apiBase, projectDir: "/local/manuscript", projectId, liveEditing: "1",
        } };
        if (selector === 'meta[name="writer-csrf-token"]' && token) return { content: token };
        return null;
      },
    },
    async fetch(url, options) {
      requests.push({ url, options });
      return { ok: true, async json() { return { success: true }; } };
    },
  };
  runApi(context);
  return { api: context.exports, requests };
}

test("live connections identify their wire revision without changing the paper selector", () => {
  const { api } = client("hub");
  const url = new URL(api.liveAddress("sections/日本語.tex"));
  assert.deepEqual(
    [url.protocol, url.searchParams.get("writer_wire"), url.searchParams.get("project"), url.searchParams.get("path")],
    ["wss:", "2", "alice/alpha", "sections/日本語.tex"],
  );
});

test("plugin writes send session CSRF and use the declared mount without working_dir", async () => {
  const { api, requests } = client("hub");
  await api.saveFile("synthetic.tex", "Synthetic content");
  await api.apiDelete("api/claims/synthetic");
  assert.equal(requests[0].url, "/plugin/writer/api/file?project=alice%2Falpha");
  assert.equal(requests[1].url, "/plugin/writer/api/claims/synthetic?project=alice%2Falpha");
  assert.equal(requests[0].options.headers["X-CSRFToken"], "rendered-session-token");
  assert.equal(requests[1].options.headers["X-CSRFToken"], "rendered-session-token");
  assert.equal(requests[0].options.credentials, "same-origin");
  assert.equal(requests[1].options.method, "DELETE");
});

test("standalone retains local directory selection and sends CSRF", async () => {
  const { api, requests } = client("standalone");
  await api.getFile("synthetic.tex");
  await api.saveFile("synthetic.tex", "Synthetic content");
  assert.equal(new URL(requests[0].url, "http://localhost").searchParams.get("working_dir"), "/local/manuscript");
  assert.equal(new URL(requests[1].url, "http://localhost").searchParams.get("working_dir"), "/local/manuscript");
  assert.equal(requests[1].options.headers["X-CSRFToken"], "rendered-session-token");
});

test("a sign names no file to save, so a server from before the signs writes nothing", async () => {
  const { api, requests } = client("hub");
  await api.signHold("synthetic.tex", "look");
  const { hold, hold_on, ...rest } = JSON.parse(requests[0].options.body);
  assert.deepEqual([hold, hold_on, Object.keys(rest)], ["look", "synthetic.tex", ["holder"]]);
});

test("a missing page token refuses a write before fetch", async () => {
  const { api, requests } = client("hub", "");
  await assert.rejects(api.saveFile("synthetic.tex", "X"), /CSRF token missing/);
  await assert.rejects(api.apiDelete("api/claims/synthetic"), /CSRF token missing/);
  assert.equal(requests.length, 0);
});


test("resources keep the rendered canonical identity independent of later navigation", async () => {
  const { api, requests } = client("hub");
  await api.projectInfo();
  await api.getFile("abstract.tex");
  for (const request of requests) {
    const url = new URL(request.url, "http://localhost");
    assert.equal(url.searchParams.get("project"), "alice/alpha");
    assert.equal(url.searchParams.has("working_dir"), false);
  }
});

test("missing page identity refuses generic reads and writes before fetch", async () => {
  const { api, requests } = client("hub", "rendered-session-token", "");
  await assert.rejects(api.projectInfo(), /project identity missing/);
  await assert.rejects(api.saveFile("abstract.tex", "X"), /project identity missing/);
  assert.equal(requests.length, 0);
});

test("conflicting selectors cannot replace a rendered page project", async () => {
  const { api, requests } = client("hub");
  await assert.rejects(api.apiGet("api/file?project=bob/beta"), /conflicts/);
  await assert.rejects(api.apiGet("api/file?project=alice/alpha&project=bob/beta"), /conflicts/);
  assert.equal(requests.length, 0);
});

test("numeric compatibility paths retain explicit URL selectors without a conflicting page query", async () => {
  const { api, requests } = client("hub");
  await api.apiGet("api/project/17/section/abstract/");
  await api.apiGet("api/project/17/manuscript-status/");
  assert.equal(requests[0].url, "/plugin/writer/api/project/17/section/abstract/");
  assert.equal(requests[1].url, "/plugin/writer/api/project/17/manuscript-status/");
});


test("PDF, DAG and downloads retain the declared custom prefix and canonical project", () => {
  const { api } = client("hub", "rendered-session-token", "alice/alpha", "/nested/custom/writer/");
  for (const endpoint of ["api/pdf?doc_type=manuscript", "api/dag?claim=synthetic", "api/pdf?download=1"]) {
    const url = new URL(api.resourceUrl(endpoint), "http://localhost");
    assert.ok(url.pathname.startsWith("/nested/custom/writer/api/"));
    assert.equal(url.searchParams.get("project"), "alice/alpha");
    assert.equal(url.searchParams.has("working_dir"), false);
  }
});


test("a site-absolute path is refused instead of being stacked onto the mount", () => {
  // A server that echoes its own mounted path (/apps/writer/api/...) would
  // otherwise be resolved to /apps/writer/apps/writer/api/... and 404.
  for (const mode of ["hub", "standalone"]) {
    const { api } = client(mode, "rendered-session-token", "alice/alpha", "/apps/writer/");
    assert.throws(() => api.resourceUrl("/apps/writer/api/thumbnail?kind=figures&path=a.png"), /app-relative/);
    assert.equal(
      new URL(api.resourceUrl("api/thumbnail?kind=figures&path=a.png"), "http://localhost").pathname,
      "/apps/writer/api/thumbnail",
    );
  }
});


// Real DOM events and actual transitive TypeScript modules preserve the mounted
// media contract without a fake InsertPanel, presence client or HTML parser.
const { JSDOM } = require("jsdom");

const enter = (fixture, place) =>
  place.dispatchEvent(new fixture.dom.window.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));

function insertClient(mode, kind, scenario = {}) {
  const apiBase = "/science/custom/writer/v2/";
  const alphaDirectory = "/local/alpha manuscript & inputs";
  const betaDirectory = "/local/beta manuscript";
  const dom = new JSDOM(`<meta name="writer-csrf-token" content="rendered-session-token"><div class="writer-app"></div><nav><button data-pane="fig"></button><button data-pane="table"></button></nav><section></section>`, { url: "http://testserver/" });
  const document = dom.window.document;
  const root = document.querySelector(".writer-app");
  Object.assign(root.dataset, { appMode: mode, apiBase, projectDir: alphaDirectory, projectId: "17" });
  const requests = [];
  const projectRequests = [];
  const insertions = [];
  const mediaPath = `01_manuscript/contents/${kind}/caption_and_media/01 result & proof.${kind === "figures" ? "png" : "csv"}`;
  const encodedPath = mediaPath.split("/").map(encodeURIComponent).join("/");
  const label = kind === "figures" ? "fig:nonempty" : "tab:nonempty";
  const entry = {
    name: "01 result & proof",
    path: `01_manuscript/contents/${kind}/caption_and_media/01 result & proof.tex`,
    label, insert: `\\ref{${label}}`, media_path: mediaPath,
    media_ext: kind === "figures" ? ".png" : ".csv",
    thumbnail_url: `api/thumbnail?kind=${kind}&path=${encodedPath}`,
    ...scenario.entry,
  };
  const globals = {
    document, location: dom.window.location, URLSearchParams, URL,
    setTimeout, clearTimeout, setInterval, clearInterval,
    async fetch(url, options) {
      const parsed = new URL(url, "http://testserver");
      if (parsed.pathname === `${apiBase}api/project-figures`) {
        projectRequests.push({ url, options });
        return { ok: true, async json() { return { doc_type: "manuscript", figures: scenario.projectFigures || [] }; } };
      }
      if (parsed.pathname === `${apiBase}api/project-figures/add`) {
        projectRequests.push({ url, options });
        return { ok: true, async json() { return scenario.addResult; } };
      }
      requests.push({ url, options });
      if (parsed.pathname !== `${apiBase}api/${kind}`) throw new Error(`Unexpected media-list URL: ${parsed.pathname}`);
      return { ok: true, async json() { return { doc_type: "manuscript", [kind]: scenario.empty ? [] : [entry] }; } };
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
  const panel = document.querySelector("section");
  const { InsertPanel } = load("./insert-panel");
  const controller = new InsertPanel({
    bar: document.querySelector("nav"), panel, getDocType: () => "manuscript",
    insertAtCursor(snippet) { insertions.push(snippet); return true; },
  });
  return { root, requests, projectRequests, insertions, panel, controller, entry, dom,
    apiBase, alphaDirectory, betaDirectory, mediaPath, encodedPath };
}

for (const mode of ["hub", "standalone"]) {
  for (const kind of ["figures", "tables"]) {
    test(`nonempty ${kind} InsertPanel retains ${mode} mount and Alpha resource identity`, { timeout: 30000 }, async () => {
      // Arrange: modules capture Alpha before another navigation changes the root data.
      const fixture = insertClient(mode, kind);
      fixture.root.dataset.projectId = "21";
      fixture.root.dataset.projectDir = fixture.betaDirectory;
      const selector = mode === "hub"
        ? "project=17"
        : `working_dir=${encodeURIComponent(fixture.alphaDirectory)}`;
      const expectedList = `${fixture.apiBase}api/${kind}?doc_type=manuscript&${selector}`;
      const expectedImage = `${fixture.apiBase}api/thumbnail?kind=${kind}&path=${fixture.encodedPath}&${selector}`;
      // Act: real public pane opening executes real renderFig/renderTable and renderList.
      fixture.controller.open(kind === "figures" ? "fig" : "table");
      await new Promise(resolve => setImmediate(resolve));
      const image = fixture.panel.querySelector("img.insert-item-thumb");
      if (!image) throw new Error(`Real nonempty ${kind} render produced no thumbnail: ${fixture.panel.innerHTML}`);
      const actualImage = image.getAttribute("src");
      const item = fixture.panel.querySelector(".insert-item");
      item.click();
      assert.deepEqual(fixture.insertions, [], "row clicks must preserve editor text");
      enter(fixture, item);
      // Assert: rendered URL, list identity and actual registered insertion callback are observed together.
      assert.deepEqual({
        listUrls: fixture.requests.map(request => request.url),
        imageUrl: actualImage,
        decodedMediaPath: new URL(actualImage, "http://testserver").searchParams.get("path"),
        insertions: fixture.insertions,
      }, {
        listUrls: [expectedList], imageUrl: expectedImage,
        decodedMediaPath: fixture.mediaPath, insertions: [fixture.entry.insert],
      });
    });
  }
}


for (const mode of ["hub", "standalone"]) {
  for (const kind of ["figures", "tables"]) {
    test(`empty ${kind} explain the selected document in ${mode}`, async (t) => {
      const fixture = insertClient(mode, kind, { empty: true });
      t.after(() => fixture.dom.window.close());
      fixture.controller.open(kind === "figures" ? "fig" : "table");
      await new Promise(resolve => setImmediate(resolve));
      assert.match(fixture.panel.textContent, new RegExp(`No ${kind} in this document yet`));
      assert.equal(fixture.panel.querySelectorAll("button").length, 0);
      assert.deepEqual(fixture.insertions, []);
    });
  }
}

test("a figure caption without an image explains the missing preview and retains explicit insertion", async (t) => {
  const fixture = insertClient("hub", "figures", { entry: { media_path: null, thumbnail_url: null } });
  t.after(() => fixture.dom.window.close());
  fixture.controller.open("fig");
  await new Promise(resolve => setImmediate(resolve));
  assert.match(fixture.panel.textContent, /picture is missing.*same name/i);
  fixture.panel.querySelector(".insert-item").click();
  assert.deepEqual(fixture.insertions, []);
  enter(fixture, fixture.panel.querySelector(".insert-item"));
  assert.deepEqual(fixture.insertions, [fixture.entry.insert]);
});

test("an existing image without a thumbnail is not described as a missing image", async (t) => {
  const fixture = insertClient("hub", "figures", { entry: { thumbnail_url: null } });
  t.after(() => fixture.dom.window.close());
  fixture.controller.open("fig");
  await new Promise(resolve => setImmediate(resolve));
  assert.match(fixture.panel.textContent, /cannot be shown small/);
  assert.doesNotMatch(fixture.panel.textContent, /picture is missing/);
});


test("a failed thumbnail explains the unavailable preview without inserting text", async (t) => {
  const fixture = insertClient("hub", "figures");
  t.after(() => fixture.dom.window.close());
  fixture.controller.open("fig");
  await new Promise(resolve => setImmediate(resolve));
  fixture.panel.querySelector("img").dispatchEvent(new fixture.dom.window.Event("error"));
  assert.match(fixture.panel.textContent, /cannot be opened/i);
  assert.equal(fixture.panel.querySelectorAll("img").length, 0);
  assert.equal(fixture.panel.querySelectorAll(".insert-item-thumb--empty").length, 1);
  assert.deepEqual(fixture.insertions, []);
  enter(fixture, fixture.panel.querySelector(".insert-item"));
  assert.deepEqual(fixture.insertions, [fixture.entry.insert]);
});


const projectFigure = {
  path: "new_figure_001.png", name: "new_figure_001", ext: ".png",
  recipe: "new_figure_001.yaml", mtime: 1, label: null, figure: null,
  thumbnail_url: "api/thumbnail?kind=figures&scope=project&path=new_figure_001.png",
};

test("a project figure is inserted with one key: copied server-side, reference at the cursor", async (t) => {
  const fixture = insertClient("hub", "figures", {
    projectFigures: [projectFigure],
    addResult: { success: true, name: "03_new_figure_001", label: "fig:03_new_figure_001",
      insert: "Figure~\\ref{fig:03_new_figure_001}", source: "new_figure_001.png", refreshed: false },
  });
  t.after(() => fixture.dom.window.close());
  fixture.controller.open("fig");
  await new Promise(resolve => setTimeout(resolve, 0));
  const section = fixture.panel.querySelector("[data-project-figures]");
  if (!section) throw new Error(`No project-figures section: ${fixture.panel.innerHTML}`);
  enter(fixture, section.querySelector("[data-path]"));
  await new Promise(resolve => setTimeout(resolve, 0));
  const add = fixture.projectRequests.find(r => new URL(r.url, "http://testserver").pathname.endsWith("/project-figures/add"));
  assert.deepEqual({
    sectionText: /new_figure_001/.test(section.textContent),
    addMethod: add && add.options.method,
    addCsrf: add && add.options.headers["X-CSRFToken"],
    addBody: add && JSON.parse(add.options.body),
    addProject: add && new URL(add.url, "http://testserver").searchParams.get("project"),
    insertions: fixture.insertions,
  }, {
    sectionText: true, addMethod: "POST", addCsrf: "rendered-session-token",
    addBody: { path: "new_figure_001.png", doc_type: "manuscript" },
    addProject: "17", insertions: ["Figure~\\ref{fig:03_new_figure_001}"],
  });
});

test("with no project figures the panel says where they come from", async (t) => {
  const fixture = insertClient("hub", "figures", { projectFigures: [] });
  t.after(() => fixture.dom.window.close());
  fixture.controller.open("fig");
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.match(fixture.panel.textContent, /Save a figure in FigRecipe/);
});

test("the figures of the paper stand above those of the project", async (t) => {
  const fixture = insertClient("hub", "figures", { projectFigures: [projectFigure], entry: { caption: "Leaves of basil." } });
  t.after(() => fixture.dom.window.close());
  fixture.controller.open("fig");
  await new Promise(resolve => setTimeout(resolve, 0));
  const names = [...fixture.panel.querySelectorAll(".insert-item-label")].map((one) => one.textContent);
  assert.deepEqual(names, ["Leaves of basil.", "new_figure_001"]);
});

test("a figure that is in the paper already is not offered again", async (t) => {
  const fixture = insertClient("hub", "figures", { projectFigures: [{ ...projectFigure, label: "fig:new" }] });
  t.after(() => fixture.dom.window.close());
  fixture.controller.open("fig");
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(fixture.panel.querySelectorAll("[data-path]").length, 0);
});

test("the panel says that FigRecipe is connected", async (t) => {
  const fixture = insertClient("hub", "figures", { projectFigures: [projectFigure] });
  t.after(() => fixture.dom.window.close());
  fixture.controller.open("fig");
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(fixture.panel.querySelector(".is-connected").textContent, "Connected to FigRecipe");
});

/** The page's own way to the server, with real modules and an answer of the server's middleware. */
function holdServerBehind(answer) {
  const context = {
    exports: {}, URLSearchParams, crypto, AbortSignal,
    document: { querySelector: (selector) => (selector === ".writer-app"
      ? { dataset: { appMode: "hub", apiBase: "/plugin/writer/", projectId: "alice/alpha" } }
      : { content: "rendered-session-token" }) },
    fetch: async () => answer,
  };
  runApi(context);
  const file = ts.transpileModule(fs.readFileSync(path.join(__dirname, "../src/file-server.ts"), "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const modules = { "./api": context.exports, "./save-queue": {} };
  const page = { exports: {}, require: (name) => modules[name], AbortSignal, Map };
  vm.runInNewContext(file, page);
  return page.exports.holdServer;
}

function refusal(type, body) {
  return {
    ok: false, status: 403, statusText: "Forbidden", redirected: false,
    headers: new Headers({ "Content-Type": type }), json: async () => JSON.parse(body),
  };
}

test("a token that counts no more is no missing right: the sign is not taken as answered", async () => {
  const server = holdServerBehind(refusal("text/html", "<h1>403</h1>"));
  await assert.rejects(server.sign("synthetic.tex", "look"), { status: 403 });
});

test("no right to write is an answer: this page asks for no hold", async () => {
  const server = holdServerBehind(refusal("application/json", '{"error": "Write access required"}'));
  assert.equal(await server.sign("synthetic.tex", "look"), null);
});
