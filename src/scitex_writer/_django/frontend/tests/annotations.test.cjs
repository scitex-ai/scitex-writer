/** The list of comments of a page: whether an answer of the server brings something new. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/annotations.ts"), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;

const comment = (id, page, more = {}) => ({ id, page, anchor: { pdfY: 1 }, text: "Why?", answers: [], ...more });

function store(...comments) {
  const context = { exports: {}, require: () => ({}) };
  vm.runInNewContext(compiled, context);
  const made = new context.exports.AnnotationStore();
  made.replaceAll(comments);
  return made;
}

test("the same comments in another order are nothing new", () => {
  const here = store(comment("b", 2), comment("a", 1));
  const same = here.isSame([comment("b", 2), comment("a", 1)]);
  assert.equal(same, true);
});

test("an answer is something new", () => {
  const here = store(comment("a", 1));
  const same = here.isSame([comment("a", 1, { answers: [{ text: "Yes." }] })]);
  assert.equal(same, false);
});

test("a comment that is gone is something new", () => {
  const here = store(comment("a", 1), comment("b", 2));
  const same = here.isSame([comment("a", 1)]);
  assert.equal(same, false);
});
