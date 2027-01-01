// The download of the PDF pane (src/pdf-controls.ts) gives what the pane shows,
// and says so when that is a preview of one section. Real TypeScript source.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const { JSDOM } = require("jsdom");
const ts = require("typescript");

function openMenu(isSectionPreview, lang, paperName = "manuscript") {
  const dom = new JSDOM(`<html lang="${lang}"><body><button id="btn-pdf-menu"></button>
    <button id="btn-pdf-download"><span>Download</span></button></body></html>`, { url: "http://testserver/" });
  const { document } = dom.window;
  const load = (name) => {
    const module = { exports: {} };
    const source = fs.readFileSync(path.join(__dirname, "../src", `${name.slice(2)}.ts`), "utf8");
    const compiled = ts.transpileModule(source, {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
    }).outputText;
    vm.runInNewContext(compiled, {
      document, window: dom.window, localStorage: dom.window.localStorage, module, exports: module.exports, require: load,
    });
    return module.exports;
  };
  const saved = [];
  dom.window.document.addEventListener("click", (event) => {
    if (event.target.tagName !== "A") return;
    event.preventDefault();
    saved.push(event.target.download);
  });
  load("./pdf-controls").wirePdfControls(document.body, {
    pdf: { downloadUrl: "http://testserver/pdf" },
    compile: { isSectionPreview, paperName },
    getCurrentPath: () => "00_shared/title.tex",
  });
  document.querySelector("#btn-pdf-menu").click();
  document.querySelector("#btn-pdf-download").click();
  return { label: document.querySelector("#btn-pdf-download span").textContent, saved };
}

for (const [section, lang, label] of [
  [true, "en", "Download this section only (preview)"],
  [true, "ja", "この章だけの PDF をダウンロード"],
  [false, "en", "Download the whole PDF"],
  [false, "ja", "論文全体の PDF をダウンロード"],
]) {
  test(`the menu says what the download gives (${section ? "section" : "whole"}, ${lang})`, () => {
    assert.equal(openMenu(section, lang).label, label);
  });
}

for (const [section, file] of [[true, "title-preview.pdf"], [false, "manuscript.pdf"]]) {
  test(`the downloaded file is named ${file}`, () => {
    assert.deepEqual(openMenu(section, "en").saved, [file]);
  });
}

test("a translation is downloaded under its own name", () => {
  assert.deepEqual(openMenu(false, "en", "manuscript.ja").saved, ["manuscript.ja.pdf"]);
});
