// The language of the text, chosen beside the section list.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");
const { JSDOM } = require("jsdom");

const JA = "languages/ja/01_manuscript/contents/";
const EN = "01_manuscript/contents/";
const LISTS = {
  "": [
    { name: "introduction", path: `${EN}introduction.tex`, filename: "introduction.tex" },
    { name: "methods", path: `${EN}methods.tex`, filename: "methods.tex" },
  ],
  ja: [
    { name: "introduction", path: `${JA}introduction.tex`, filename: "introduction.tex" },
    { name: "methods", path: `${EN}methods.tex`, filename: "methods.tex", untranslated: true },
  ],
};

function page(kept) {
  const dom = new JSDOM('<html lang="en"><body><div id="tabs"></div></body></html>', {
    url: "http://localhost/",
  });
  const { document, localStorage, Event } = dom.window;
  if (kept !== undefined) localStorage.setItem("key", kept);
  const loaded = new Map([
    ["./api", { exports: { listSections: async (_, language) => ({ sections: LISTS[language] }) } }],
  ]);
  const load = (name) => {
    if (!loaded.has(name)) {
      const source = fs.readFileSync(path.join(__dirname, "../src", `${name.slice(2)}.ts`), "utf8");
      const compiled = ts.transpileModule(source, {
        compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
      }).outputText;
      const module = { exports: {} };
      loaded.set(name, module);
      vm.runInNewContext(compiled, {
        console, document, localStorage, module, Intl, exports: module.exports, require: load,
      });
    }
    return loaded.get(name).exports;
  };
  const tabs = document.querySelector("#tabs");
  const choice = (languages, onChoose = async () => true) => {
    const made = new (load("./paper-language").PaperLanguage)(tabs, languages, "key", onChoose);
    return { made, select: document.querySelector("#paper-language-select") };
  };
  return { load, tabs, choice, localStorage, Event };
}

const BOTH = { original: "en", others: ["ja"] };
const settled = () => new Promise((resolve) => setTimeout(resolve));

test("every language is offered by its own name, the original first", () => {
  const { select } = page().choice(BOTH);
  assert.deepEqual([...select.options].map((o) => [o.value, o.textContent]), [["", "English"], ["ja", "日本語"]]);
});

test("a paper in one language shows no choice", () => {
  assert.equal(page().choice({ original: "en", others: [] }).select.hidden, true);
});

test("the choice is kept for the next visit", async () => {
  const { choice, localStorage, Event } = page();
  const { select } = choice(BOTH);
  select.value = "ja";
  select.dispatchEvent(new Event("change"));
  await settled();
  assert.equal(localStorage.getItem("key"), "ja");
});

test("the page opens in the language chosen before", () => {
  assert.equal(page("ja").choice(BOTH).made.current, "ja");
});

test("a kept language that the paper no longer has is not opened", () => {
  assert.equal(page("fr").choice(BOTH).made.current, "");
});

test("when the page stays, the choice goes back", async () => {
  const { choice, localStorage } = page();
  const { made, select } = choice(BOTH, async () => false);
  assert.deepEqual([await made.choose("ja"), select.value, localStorage.getItem("key")], [false, "", null]);
});

async function japanese() {
  const { load, tabs } = page();
  const opened = [];
  const sections = new (load("./sections").SectionTabs)(tabs, (section) => opened.push(section.path));
  sections.language = "ja";
  await sections.load("manuscript");
  return { sections, tabs, opened };
}

test("the Japanese text of the first section opens", async () => {
  assert.deepEqual((await japanese()).opened, [`${JA}introduction.tex`]);
});

test("a section without a translation says so", async () => {
  const options = [...(await japanese()).tabs.querySelectorAll("option")];
  assert.deepEqual(options.map((o) => o.textContent), ["1. Introduction", "2. Methods (not translated)"]);
});

test("the same section is found from its text in the other language", async () => {
  const { sections } = await japanese();
  assert.equal(sections.sameSection(`${EN}introduction.tex`).path, `${JA}introduction.tex`);
});

test("a line of the original is not looked for in the translation", async () => {
  const { sections } = await japanese();
  assert.equal(sections.findByFile(`${EN}introduction.tex`), null);
});

test("a section shown from the original is found by its file", async () => {
  const { sections } = await japanese();
  assert.equal(sections.findByFile(`${EN}methods.tex`).path, `${EN}methods.tex`);
});
