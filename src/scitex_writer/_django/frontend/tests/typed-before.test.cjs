/** What was typed before the page had the shared text finds its place in it, or says that it has none. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/typed-before.ts"), "utf8");
const sandbox = { exports: {} };
vm.runInNewContext(
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText,
  sandbox,
);
const { carried, oneChange } = sandbox.exports;
const put = (text, change) => change && text.slice(0, change.from) + change.text + text.slice(change.to);

const CASES = [
  ["nobody else wrote", "Mice.", "Mice.", "Mice sleep.", "Mice sleep."],
  ["both at the same place", "Mice.", "Mice.xx", "Mice.bb", "Mice.xxbb"],
  ["they before, I behind", "One. Two.", "New. One. Two.", "One. Two. End.", "New. One. Two. End."],
  ["I before, they behind", "One. Two.", "One. Two. End.", "New. One. Two.", "New. One. Two. End."],
  ["both changed the same word", "Mice sleep.", "Rats sleep.", "Cats sleep.", null],
  ["they removed the words I changed", "One. Two. Three.", "One. Three.", "One. Two! Three.", null],
  ["I wrote into words they removed", "One. Two. Three.", "One. Three.", "One. Twxo. Three.", null],
  ["both in Japanese at the same place", "眠り。", "眠り。朝。", "眠り。夜。", "眠り。朝。夜。"],
];
for (const [name, base, shared, mine, expected] of CASES) {
  test(`typed before: ${name}`, () => {
    // Arrange
    const change = carried(base, shared, mine);
    // Act
    const text = put(shared, change);
    // Assert
    assert.equal(text, expected);
  });
}

test("a letter of two halves is never cut", () => {
  // Arrange
  const [before, after] = ["a\u{1F600}b", "a\u{1F601}b"];
  // Act
  const change = oneChange(before, after);
  // Assert
  assert.equal(change.text, "\u{1F601}");
});
