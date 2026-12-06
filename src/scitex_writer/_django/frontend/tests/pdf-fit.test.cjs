// Which fit the PDF pane uses (src/pdf-viewer.ts, fitModeFor).
// Seen on a 390x844 phone (2026-12-06): the compiled abstract filled a third
// of the screen at an unreadable size, the sheet's print margins around it. The
// phone layout now fits the page's TEXT block; the desktop layout keeps fitting
// the whole sheet, however narrow its pane. Real TypeScript source; its imports
// are not needed by the pure function under test, so they resolve to empty
// modules.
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

test("the phone layout fits the text block", () => {
  assert.deepEqual(
    [320, 390, 430].map((w) => lib.fitModeFor(true, w)),
    ["content", "content", "content"],
  );
});

test("the desktop layout keeps fitting the whole sheet, even in a narrow pane", () => {
  assert.deepEqual(
    [420, 548, 1280].map((w) => lib.fitModeFor(false, w)),
    ["sheet", "sheet", "sheet"],
  );
});

test("a pane not laid out yet (width 0) keeps the sheet fit", () => {
  assert.equal(lib.fitModeFor(true, 0), "sheet");
});
