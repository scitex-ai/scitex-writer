// Title and authors as plain values: what a person types becomes the TeX of the
// two files, and is read back the same.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

function load() {
  const source = fs.readFileSync(path.join(__dirname, "../src/front-matter.ts"), "utf8");
  const compiled = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const module = { exports: {} };
  vm.runInNewContext(compiled, { module, exports: module.exports });
  return module.exports;
}

const { readTitle, writeTitle, readAuthors, writeAuthors } = load();
const plain = (value) => JSON.parse(JSON.stringify(value));
const shared = path.join(__dirname, "../../../../../00_shared");
const TITLE = fs.readFileSync(path.join(shared, "title.tex"), "utf8");
const AUTHORS = fs.readFileSync(path.join(shared, "authors.tex"), "utf8");

test("the title of a new project is read", () => {
  assert.equal(readTitle(TITLE), "Your Manuscript Title Here");
});

for (const title of [
  "焼結温度がジルコニアの強度に与える影響",
  "Strength & toughness: 50% more",
  "Growth of $x_1$ in H_2 at \\textit{low} pressure",
  "A {b and c",
  "Costs $5 a kilo",
]) {
  test(`a title is read back as typed: ${title}`, () => {
    assert.equal(readTitle(writeTitle(TITLE, title)), title.replace("H_2", "H_2"));
  });
}

test("characters that TeX reserves are written so that they print", () => {
  assert.match(writeTitle(TITLE, "R&D #1: 50%_x"), /\n%?R\\&D \\#1: 50\\%\\_x\n/);
});

test("the notes of the file stay when the title changes", () => {
  assert.equal(writeTitle(TITLE, "New").replace("New", "Your Manuscript Title Here"), TITLE);
});

test("the authors of a new project are read", () => {
  const value = plain(readAuthors(AUTHORS));
  assert.deepEqual(
    [value.authors.length, value.authors[0], value.email],
    [3, {
      name: "First Author",
      affiliations: ["First Institution, Department, City, Country"],
      corresponding: true,
    }, "your.email@institution.edu"],
  );
});

const TEAM = {
  authors: [
    { name: "渡邉 裕亮", affiliations: ["東京大学", "R&D, Tokyo"], corresponding: true },
    { name: "Ann O'Neil", affiliations: ["東京大学"], corresponding: false },
    { name: "Bo", affiliations: [], corresponding: false },
  ],
  email: "a_b@example.org",
};

test("authors are read back as typed", () => {
  assert.deepEqual(plain(readAuthors(writeAuthors(AUTHORS, TEAM))), TEAM);
});

test("a shared affiliation is written once", () => {
  assert.equal(writeAuthors(AUTHORS, TEAM).match(/東京大学/g).length, 1);
});

for (const [what, text] of [
  ["another command", "\\author{A}\n\\affiliation{B}\n"],
  ["a note in the author's own words", "\\author{A\\corref{c}}\n\\cortext[c]{Both contributed.}\n"],
  ["plain words", "A, B and C\n"],
]) {
  test(`a file with ${what} is not shown as fields`, () => {
    assert.equal(readAuthors(text), null);
  });
}
