// Which fit the PDF pane uses (src/pdf-viewer.ts, fitModeFor).
// Seen on a 390x844 phone (2026-12-06): the compiled abstract filled a third
// of the screen at an unreadable size, the sheet's print margins around it. A
// narrow pane now fits the page's TEXT block; a desktop pane keeps fitting the
// whole sheet. Real TypeScript source; its imports are not needed by the pure
// function under test, so they resolve to empty modules.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/pdf-viewer.ts"), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;

function load() {
  const context = { exports: {}, require: () => ({}) };
  vm.runInNewContext(compiled, context);
  return context.exports;
}

const lib = load();

test("a phone-width pane fits the text block", () => {
  assert.deepEqual([320, 390, 430].map(lib.fitModeFor), ["content", "content", "content"]);
});

test("a desktop or tablet pane keeps fitting the whole sheet", () => {
  assert.deepEqual([600, 768, 1280].map(lib.fitModeFor), ["sheet", "sheet", "sheet"]);
});

test("a pane not laid out yet (width 0) keeps the sheet fit", () => {
  assert.equal(lib.fitModeFor(0), "sheet");
});
