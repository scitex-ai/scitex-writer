// The collaboration pane says who is here. Its heartbeat must carry the token
// the page was rendered with (a server may keep the cookie from scripts), and a
// heartbeat that fails must replace "Connecting…" by the reason. Real presence
// and api modules and a real DOM (jsdom); only the network is answered here.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");
const { JSDOM } = require("jsdom");

const PAGE = `<!doctype html><html lang="en">
<head><meta name="writer-csrf-token" content="rendered-session-token"></head><body>
<div class="writer-app" data-app-mode="hub" data-api-base="/apps/writer/" data-project-id="7"></div>
<div id="panel"><p>Here now<span data-presence-count> (2)</span>:</p>
<ul data-presence-list><li>Connecting…</li></ul></div></body></html>`;

async function firstBeat(respond) {
  const dom = new JSDOM(PAGE, { url: "http://testserver/apps/writer/" });
  const { document } = dom.window;
  const requests = [];
  const globals = {
    document, location: dom.window.location, URLSearchParams, URL, console,
    window: { setTimeout() {} },
    async fetch(url, options) {
      requests.push({ url, headers: options?.headers ?? {} });
      return respond(url);
    },
  };
  const modules = new Map();
  function load(name) {
    if (modules.has(name)) return modules.get(name).exports;
    const source = fs.readFileSync(path.join(__dirname, "..", "src", `${name}.ts`), "utf8");
    const module = { exports: {} };
    modules.set(name, module);
    const code = ts.transpileModule(source, {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
    }).outputText;
    vm.runInNewContext(code, {
      ...globals, module, exports: module.exports, require: (id) => load(id.replace("./", "")),
    });
    return module.exports;
  }
  const panel = document.querySelector("#panel");
  load("presence").startPresence(panel, "7", "manuscript");
  await new Promise((resolve) => setTimeout(resolve, 20));
  return { panel, requests };
}

const users = { ok: true, status: 200, async json() { return { success: true, users: [{ username: "alice", section: "" }] }; } };

test("the heartbeat carries the token the page was rendered with", async () => {
  const { requests } = await firstBeat(() => users);
  assert.equal(requests[0].headers["X-CSRFToken"], "rendered-session-token");
});

test("a heartbeat that succeeds lists who is here", async () => {
  const { panel } = await firstBeat(() => users);
  assert.equal(panel.querySelector("[data-presence-list]").textContent.trim(), "alice");
});

test("a refused heartbeat replaces the list and the count", async () => {
  const { panel } = await firstBeat(() => ({ ok: false, status: 403 }));
  assert.equal(panel.textContent.replace(/\s+/g, " ").trim(), "Here now: It is not known just now who is here. Trying again.");
});
