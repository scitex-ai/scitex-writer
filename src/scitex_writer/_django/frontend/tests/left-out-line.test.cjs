/** Chapters that are still empty: one short line, and their names only for who asks. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const { JSDOM } = require("jsdom");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/left-out-line.ts"), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;

async function line(lang, titles) {
  const { window } = new JSDOM(`<html lang="${lang}"><body><div id="pdf"></div></body></html>`);
  const sections = titles.map((title) => ({ title, file: `${title}.tex` }));
  const modules = {
    "./api": { leftOutSections: async () => ({ sections }) },
    "./front-matter-i18n": { sectionNameInPageLanguage: () => null },
  };
  const sandbox = { exports: {}, document: window.document, console, require: (name) => modules[name] };
  vm.runInNewContext(compiled, sandbox);
  const opened = [];
  await new sandbox.exports.LeftOutLine(window.document.querySelector("#pdf"), (file) => opened.push(file)).refresh("manuscript");
  return { element: window.document.querySelector(".left-out-line"), opened };
}

const seen = (element) => {
  const copy = element.cloneNode(true);
  copy.querySelectorAll("[hidden]").forEach((one) => one.remove());
  return copy.textContent;
};

for (const [lang, titles, words] of [
  ["ja", ["Keywords", "Ethics"], "まだ空の章が 2 つあります（PDF には出ません）章を見る"],
  ["en", ["Keywords", "Ethics"], "2 sections are still empty (not in the PDF)Show them"],
  ["en", ["Keywords"], "1 section is still empty (not in the PDF)Show it"],
]) {
  test(`one short line: ${lang}, ${titles.length}`, async () => {
    // Arrange
    const { element } = await line(lang, titles);
    // Act
    const text = seen(element);
    // Assert
    assert.equal(text, words);
  });
}

test("the names come when they are asked for, and open their chapter", async () => {
  // Arrange
  const { element, opened } = await line("ja", ["Keywords", "Ethics"]);
  // Act
  element.querySelector(".left-out-show").click();
  element.querySelectorAll(".left-out-name")[1].click();
  // Assert
  assert.deepEqual([element.querySelector(".left-out-names").hidden, opened], [false, ["Ethics.tex"]]);
});
