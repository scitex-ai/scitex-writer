/** Which lines changed since the last reading, and in how many places. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/since-read-lines.ts"), "utf8");
const lines = {};
vm.runInNewContext(
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText,
  { exports: lines },
);
const plain = (value) => JSON.parse(JSON.stringify(value));
const same = (text) => ({ text, kind: "same", step: null });
const fresh = (text, step = 1) => ({ text, kind: "new", step });
const gone = (text, step = 1) => ({ text, kind: "gone", step });

test("a word that took the place of another is one place", () => {
  const pieces = [same("for "), gone("8 "), fresh("10 "), same("hours. "), fresh("Then we stopped.")];
  assert.equal(lines.countPlaces(pieces), 2);
});

test("only the steps asked for are counted", () => {
  const pieces = [same("a "), fresh("b ", 1), same("c "), fresh("d", 2)];
  assert.equal(lines.countPlaces(pieces, (step) => step === 2), 1);
});

test("a line without a change is left out, and it is said", () => {
  const pieces = [same("One.\nTwo.\nThree "), fresh("new "), same("words.\nFour.\n")];
  const found = plain(lines.changedLines(pieces));
  assert.deepEqual(found, [
    { gap: true, steps: [1], pieces: [same("Three "), fresh("new "), same("words.\n")] },
  ]);
});

test("a line says each step that changed it, the earliest first", () => {
  const found = plain(lines.changedLines([fresh("b ", 3), same("a "), gone("c", 2)]));
  assert.deepEqual(found.map(({ steps }) => steps), [[2, 3]]);
});

test("empty lines that stayed are no gap", () => {
  const found = plain(lines.changedLines([fresh("One.\n"), same("\n\n"), fresh("Two.\n", 2)]));
  assert.deepEqual(found.map(({ gap }) => gap), [false, false]);
});
