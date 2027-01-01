/** Which words a proposal takes out and puts in, in English, Japanese and LaTeX. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/proposed-words.ts"), "utf8");
const words = {};
vm.runInNewContext(
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText,
  { exports: words, Intl },
);
const SIGN = { same: "", new: "+", gone: "-" };
const shown = (before, after) =>
  Array.from(words.proposedPieces(before, after), ({ kind, text }) => (SIGN[kind] ? `[${SIGN[kind]}${text}]` : text)).join("");

test("a word in the place of another is shown as both", () => {
  assert.equal(shown("The mice rested.", "The rats rested."), "The [-mice][+rats] rested.");
});

test("Japanese without spaces is compared word by word", () => {
  assert.equal(shown("差は大きいです。", "差は小さいです。"), "差は[-大きい][+小さい]です。");
});

test("a changed number is shown whole", () => {
  assert.equal(shown("It took 12.5 s.", "It took 12.7 s."), "It took [-12.5][+12.7] s.");
});

test("a LaTeX command is not cut in two", () => {
  assert.equal(shown("See \\cite{ada}.", "See \\citet{ada}."), "See [-\\cite][+\\citet]{ada}.");
});

test("two places in one paragraph are two changes", () => {
  assert.equal(shown("One old word, one bad end.", "One new word, one good end."), "One [-old][+new] word, one [-bad][+good] end.");
});

test("a paragraph taken out leaves nothing new", () => {
  assert.equal(shown("The mice rested.", ""), "[-The mice rested.]");
});

test("without what goes out the new paragraph stands there", () => {
  const before = "練習した群は速くなりました。\nThe \\vclaim{a} was 3.5.";
  const after = "練習した群は、\\vclaim{b} だけ速くなりました。\nIt was 4.";
  const pieces = Array.from(words.proposedPieces(before, after));
  const read = (without) => pieces.filter(({ kind }) => kind !== without).map(({ text }) => text).join("");
  assert.deepEqual([read("gone"), read("new")], [after, before]);
});

test("a very long paragraph is shown as one change", () => {
  const many = (word) => Array.from({ length: 2500 }, (_, i) => `${word}${i}`).join(" ");
  const kinds = Array.from(words.proposedPieces(many("a"), many("b")), ({ kind }) => kind);
  assert.deepEqual(kinds, ["gone", "new", "same"]); // both end with the same number
});

test("a paragraph that stands there twice has no place", () => {
  assert.deepEqual([words.onlyPlace("a b a", "a"), words.onlyPlace("a b", "b"), words.onlyPlace("a", "c")], [-1, 2, -1]);
});
