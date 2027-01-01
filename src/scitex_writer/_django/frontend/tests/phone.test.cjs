// The phone's order of the sections, and the width of the text in a PDF.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

function load(name) {
  const source = fs.readFileSync(path.join(__dirname, "../src", `${name}.ts`), "utf8");
  const compiled = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const context = { exports: {}, require: () => ({}) };
  vm.runInNewContext(compiled, context);
  return context.exports;
}

const sections = (...names) => names.map((name) => ({ name, path: `${name}.tex`, filename: `${name}.tex` }));
const ordered = (list) => Array.from(load("section-order").inPaperOrder(list), (section) => section.name);

test("a paper begins with its abstract and ends with what stands beside it", () => {
  assert.deepEqual(
    ordered(sections("abstract", "data_availability", "discussion", "highlights", "introduction", "methods", "results", "wordcount")),
    ["abstract", "introduction", "methods", "results", "discussion", "highlights", "data_availability", "wordcount"],
  );
});

test("the title and the authors stand above the abstract", () => {
  assert.deepEqual(ordered(sections("abstract", "authors", "title")), ["title", "authors", "abstract"]);
});

test("a section with a name of its own stays with the text", () => {
  assert.deepEqual(
    ordered(sections("abstract", "field_notes", "highlights", "results")),
    ["abstract", "results", "field_notes", "highlights"],
  );
});

test("numbered files keep their numbers' order", () => {
  assert.deepEqual(
    ordered(sections("title", "01_introduction", "02_results", "03_methods")),
    ["title", "01_introduction", "02_results", "03_methods"],
  );
});

test("a kept copy stays behind its original", () => {
  const list = sections("introduction", "introduction_copy2", "abstract");
  list[1].copy_of = "introduction";
  assert.deepEqual(ordered(list), ["abstract", "introduction", "introduction_copy2"]);
});

const lines = (count, left, right) => Array.from({ length: count }, () => ({ left, right }));
const range = (boxes) => Array.from(load("pdf-text-fit").textRange(boxes));

test("a mark in the margin does not count as the text's edge", () => {
  assert.deepEqual(range([...lines(40, 100, 500), { left: 560, right: 590 }]), [100, 500]);
});

test("line numbers stay on the screen", () => {
  assert.deepEqual(range([...lines(40, 100, 500), ...lines(40, 85, 90)]), [85, 500]);
});

test("a page without text has no range", () => {
  assert.deepEqual(range([]), [0, 0]);
});
