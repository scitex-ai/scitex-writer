/** What others wrote beside the PDF since this person last had the comments before their eyes. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/new-comments.ts"), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;

/** Each visit is a new page in the same browser. */
function browser() {
  const kept = new Map();
  const storage = { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) };
  const visit = (key = "ada:paper") => {
    const context = { exports: {}, require: () => ({}), window: { localStorage: storage } };
    vm.runInNewContext(compiled, context);
    return new context.exports.SeenComments(key);
  };
  return { visit, storage };
}

const at = (second) => new Date(second * 1000).toISOString();
const question = (more = {}) => ({ id: "1", me: true, ts: at(10), answers: [], ...more });
const answer = (second, more = {}) => ({ name: "Bob", agent: false, me: false, at: second, text: "Yes.", ...more });

test("an answer of somebody else is new", () => {
  const seen = browser().visit();
  const count = seen.count([question({ answers: [answer(20)] })]);
  assert.equal(count, 1);
});

test("a question of somebody else is new", () => {
  const seen = browser().visit();
  const count = seen.count([question({ me: false })]);
  assert.equal(count, 1);
});

test("the own words are not", () => {
  const seen = browser().visit();
  const count = seen.count([question({ answers: [answer(20, { me: true })] })]);
  assert.equal(count, 0);
});

test("an answer on its way to the paper is not", () => {
  const seen = browser().visit();
  const count = seen.count([question({ answers: [{ text: "Yes.", name: "", agent: false, mark: "a" }] })]);
  assert.equal(count, 0);
});

test("what has been before the eyes is not new at the next visit either", () => {
  const { visit } = browser();
  visit().see([question({ answers: [answer(20)] })]);
  const count = visit().count([question({ answers: [answer(20)] })]);
  assert.equal(count, 0);
});

test("what comes after that is", () => {
  const { visit } = browser();
  visit().see([question({ answers: [answer(20)] })]);
  const count = visit().count([question({ answers: [answer(20), answer(30)] })]);
  assert.equal(count, 1);
});

test("a deleted comment brings nothing back", () => {
  const { visit } = browser();
  const seen = visit();
  seen.see([question({ answers: [answer(20), answer(30)] })]);
  seen.see([question({ answers: [answer(20)] })]);
  const count = seen.count([question({ answers: [answer(20), answer(30)] })]);
  assert.equal(count, 0);
});

test("each paper has its own", () => {
  const { visit } = browser();
  visit("ada:one").see([question({ answers: [answer(20)] })]);
  const count = visit("ada:two").count([question({ answers: [answer(20)] })]);
  assert.equal(count, 1);
});

test("a browser that keeps nothing still counts, and forgets with the page", () => {
  const { visit, storage } = browser();
  storage.getItem = storage.setItem = () => {
    throw new Error("not allowed");
  };
  const seen = visit();
  const before = seen.count([question({ answers: [answer(20)] })]);
  seen.see([question({ answers: [answer(20)] })]);
  assert.deepEqual([before, seen.count([question({ answers: [answer(20)] })])], [1, 0]);
});

test("what stands on another PDF of the paper has not been seen with this one", () => {
  const seen = browser().visit();
  seen.see([question({ paper: "manuscript", answers: [answer(30)] })]);
  const count = seen.count([question({ paper: "manuscript.ja", answers: [answer(20)] })]);
  assert.equal(count, 1);
});
