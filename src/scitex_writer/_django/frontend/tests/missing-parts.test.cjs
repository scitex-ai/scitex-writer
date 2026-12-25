// The line above the text that says what this server cannot do for the paper.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");
const { JSDOM } = require("jsdom");

function page(lang, parts, mode = "hub") {
  const dom = new JSDOM(`<html lang="${lang}"><body><div class="writer-app" data-app-mode="${mode}"></div><div id="text"></div></body></html>`);
  const { document } = dom.window;
  const load = (name) => {
    const source = fs.readFileSync(path.join(__dirname, "../src", `${name.slice(2)}.ts`), "utf8");
    const compiled = ts.transpileModule(source, {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
    }).outputText;
    const module = { exports: {} };
    vm.runInNewContext(compiled, { document, module, exports: module.exports, require: load });
    return module.exports;
  };
  load("./missing-parts-banner").showMissingParts(document.querySelector("#text"), parts);
  return document.body.textContent;
}

const LETTERS = { key: "letters", language: "ja", missing: ["xelatex"], packages: [], message: "Japanese packages are missing on this server" };

test("nothing missing: no line", () => {
  assert.equal(page("en", []), "");
});

test("an older server that says nothing: no line", () => {
  assert.equal(page("en", undefined), "");
});

test("the server's words in English", () => {
  assert.equal(page("en", [LETTERS]), LETTERS.message);
});

for (const lang of ["en", "ja"]) {
  test(`the author's own computer: what to install (${lang})`, () => {
    const parts = [{ ...LETTERS, packages: ["texlive-xetex", "fonts-noto-cjk"] }];
    assert.match(page(lang, parts, "standalone"), /texlive-xetex(, |、)fonts-noto-cjk/);
  });
}

test("the same in Japanese", () => {
  assert.match(page("ja", [LETTERS]), /日本語の文字を印刷する部品が入っていないため、この論文のPDFを作れません/);
});
