// The side panel offers only what works.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");
const { JSDOM } = require("jsdom");

/** The panel's text, with `entries` in its "Import / Export" list. */
function panel(entries, lang = "en") {
  const dom = new JSDOM(`<html lang="${lang}"><body><aside></aside></body></html>`, {
    url: "http://localhost/",
  });
  const { document, localStorage } = dom.window;
  localStorage.setItem("writer-details-open", '["import-export"]');
  const loaded = new Map();
  const load = (name) => {
    if (!loaded.has(name)) {
      const source = fs.readFileSync(path.join(__dirname, "../src", `${name.slice(2)}.ts`), "utf8");
      const compiled = ts.transpileModule(source, {
        compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
      }).outputText;
      const module = { exports: {} };
      loaded.set(name, module);
      vm.runInNewContext(compiled, {
        console, document, localStorage, module, navigator: dom.window.navigator,
        window: dom.window, exports: module.exports, require: load,
      });
    }
    return loaded.get(name).exports;
  };
  if (entries.length) load("./import-export").importExportEntries.push(...entries);
  const aside = document.querySelector("aside");
  new (load("./details-panel").DetailsPanel)(aside);
  return aside.textContent;
}

const ZIP = { title: "ZIP file", icon: "fa-file-zipper", render: () => "<button>Choose a file</button>" };

test("no working entry: no Import / Export section", () => {
  assert.doesNotMatch(panel([]), /Import \/ Export/);
});

test("the same in Japanese", () => {
  assert.doesNotMatch(panel([], "ja"), /インポート/);
});

test("nothing in the panel is marked as unfinished", () => {
  assert.doesNotMatch(panel([]), /WIP/);
});

test("the first working entry brings the section", () => {
  assert.match(panel([ZIP]), /Import \/ Export[\s\S]*ZIP file[\s\S]*Choose a file/);
});

test("the other sections stay", () => {
  assert.match(panel([]), /Shortcuts/);
});
