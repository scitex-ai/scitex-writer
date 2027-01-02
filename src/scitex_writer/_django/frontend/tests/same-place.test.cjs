/** Text and PDF stay at the same section when one is exchanged for the other. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/same-place.ts"), "utf8");
const same = {};
vm.runInNewContext(
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText,
  { exports: same },
);
const PLACES = [
  { path: "abstract", page: 1 },
  { path: "introduction", page: 2 },
  { path: "methods", page: 2 },
  { path: "results", page: 5 },
];

test("the PDF goes to the page where the open section begins", () => {
  assert.equal(same.pageFor(PLACES, "results", 1), 5);
});

test("the PDF stays when the open section goes on at the shown page", () => {
  assert.equal(same.pageFor(PLACES, "methods", 4), null);
});

test("the PDF stays when nobody knows where the section is", () => {
  assert.equal(same.pageFor(PLACES, "title", 3), null);
});

test("the text of the page that was read is opened", () => {
  assert.equal(same.sectionFor(PLACES, 4, "abstract"), "methods");
});

test("a heading on the page takes priority over the preceding section", () => {
  assert.equal(same.sectionFor(PLACES, 2, "abstract"), "methods");
});

test("the open section stays when it is on the page that was read", () => {
  assert.equal(same.sectionFor(PLACES, 2, "introduction"), null);
});

test("without places the open section stays", () => {
  assert.equal(same.sectionFor([], 2, "introduction"), null);
});
