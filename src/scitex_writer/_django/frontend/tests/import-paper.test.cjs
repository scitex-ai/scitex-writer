/** "Import paper" asks before anything is replaced, and says what is refused. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");
const { JSDOM } = require("jsdom");

class HttpError extends Error {
  constructor(status, body) {
    super(String(status));
    this.body = body;
  }
}

const FOUND = {
  version: "v1", title: "Shade", authors: ["A. Visitor"], abstract: true,
  sections: ["Introduction"], references: [], files: [], replaced: ["a.tex"],
  taken_out: [], added: [], notes: [],
};

/** The dialog of a page in `lang`, with the server `importPaper`. */
function dialog(importPaper, lang = "en", files = []) {
  const dom = new JSDOM(`<html lang="${lang}"><body></body></html>`);
  const { document, HTMLDialogElement } = dom.window;
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
  const modules = { "./api": { HttpError, importPaper, papersThere: async () => ({ files, imported: false }) } };
  const load = (name) => {
    const source = fs.readFileSync(path.join(__dirname, "../src", name), "utf8");
    const compiled = ts.transpileModule(source, {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
    }).outputText;
    const sandbox = {
      exports: {}, document, console: { error() {} }, require: (wanted) => modules[wanted],
    };
    vm.runInNewContext(compiled, sandbox);
    return sandbox.exports;
  };
  modules["./import-paper-i18n"] = load("import-paper-i18n.ts");
  const { ImportPaper } = load("import-paper.ts");
  new ImportPaper({
    beforeImport: async () => true, afterImport: async () => {}, makePdf() {},
  }).open();
  const input = document.querySelector("input[type=file]");
  return {
    text: () => document.querySelector(".import-paper").textContent,
    press: (label) => [...document.querySelectorAll("button")]
      .find((button) => button.textContent === label).click(),
    async choose() {
      Object.defineProperty(input, "files", { value: [{ name: "paper.zip" }], configurable: true });
      input.dispatchEvent(new dom.window.Event("change"));
      await settle();
    },
  };
}
const settle = () => new Promise((resolve) => setImmediate(resolve));

test("the files that will be replaced are named", async () => {
  // Arrange
  const page = dialog(async () => FOUND);
  // Act
  await page.choose();
  // Assert
  assert.match(page.text(), /replaced or taken out \(1\):a\.tex/);
});

test("reading the ZIP agrees to nothing", async () => {
  // Arrange
  const versions = [];
  const page = dialog(async (_zip, version) => (versions.push(version), FOUND));
  // Act
  await page.choose();
  // Assert
  assert.deepEqual(versions, [undefined]);
});

test("the agreement names the version that was shown", async () => {
  // Arrange
  const versions = [];
  const page = dialog(async (_zip, version) => (versions.push(version), FOUND));
  await page.choose();
  // Act
  page.press("Replace and import");
  await settle();
  // Assert
  assert.equal(versions.at(-1), "v1");
});

test("a refused ZIP is explained in the language of the page", async () => {
  // Arrange
  const page = dialog(async () => {
    throw new HttpError(400, { code: "zip_link", error: "A link: x", values: { name: "x" } });
  }, "ja");
  // Act
  await page.choose();
  // Assert
  assert.match(page.text(), /リンクが入っています：x/);
});

test("a paper that lies in the project is read with one click", async () => {
  // Arrange
  const read = [];
  const page = dialog(async (paper) => (read.push(paper), FOUND), "en", ["draft.docx"]);
  await settle();
  // Act
  page.press("draft.docx");
  await settle();
  // Assert
  assert.deepEqual(read, ["draft.docx"]);
});
