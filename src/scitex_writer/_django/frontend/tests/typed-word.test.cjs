/** A word the author typed before a reference is not printed twice. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/typed-word.ts"), "utf8");
const sandbox = { exports: {} };
vm.runInNewContext(ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText, sandbox);
const { withoutTypedWord } = sandbox.exports;

for (const [before, expected] of [
  ["Leaves grew (Figure~", "\\ref{fig:1}"],
  ["Leaves grew (Fig. ", "\\ref{fig:1}"],
  ["Leaves grew (Figure", "~\\ref{fig:1}"],
  ["Leaves grew (", "Figure~\\ref{fig:1}"],
]) {
  test(`after "${before}" comes ${expected}`, () => {
    // Arrange
    const snippet = "Figure~\\ref{fig:1}";
    // Act
    const inserted = withoutTypedWord(before, snippet);
    // Assert
    assert.equal(inserted, expected);
  });
}
