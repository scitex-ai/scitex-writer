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

function page(lang = "en") {
  const dom = new JSDOM('<html lang="' + lang + '"><body><div id="tabs"></div><select id="paper-language-select" hidden></select></body></html>', {
    url: "http://localhost/",
  });
  const { document, Event } = dom.window;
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
        console, document, window: { matchMedia: () => ({ matches: false }) }, module, Intl, URLSearchParams, exports: module.exports, require: load,
      });
    }
    return loaded.get(name).exports;
  };
  const tabs = document.querySelector("#tabs");
  const choice = (languages, onChoose = async () => true) => {
    const select = document.querySelector("#paper-language-select");
    return { made: new (load("./paper-language").PaperLanguage)(select, languages, onChoose), select };
  };
  return { load, tabs, choice, Event };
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

test("another language is chosen in the menu", async () => {
  const { choice, Event } = page();
  const { made, select } = choice(BOTH);
  select.value = "ja";
  select.dispatchEvent(new Event("change"));
  await settled();
  assert.equal(made.current, "ja");
});

test("the text opens in the language of the page", () => {
  assert.equal(page("ja").choice(BOTH).made.current, "ja");
});

test("a page in a language the paper does not have shows the original", () => {
  assert.equal(page("fr").choice(BOTH).made.current, "");
});

test("when the page stays, the choice goes back", async () => {
  const { choice } = page();
  const { made, select } = choice(BOTH, async () => false);
  assert.deepEqual([await made.choose("ja"), select.value], [false, ""]);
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
  const options = [...(await japanese()).tabs.querySelectorAll('option:not([value="*"])')];
  assert.deepEqual(options.map((o) => o.textContent), ["1. Introduction", "2. Methods (not translated)"]);
});

test("a section without a translation names the language it is still in", async () => {
  const { sections, tabs } = await japanese();
  sections.original = "en";
  await sections.load("manuscript");
  assert.equal(tabs.querySelectorAll('option:not([value="*"])')[1].textContent, "2. Methods (still in English)");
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

test("the list says how long a section is, by the language of its text", async () => {
  const { load, tabs } = page();
  const sections = new (load("./sections").SectionTabs)(tabs, () => {});
  sections.language = "ja";
  LISTS.ja[0].length = { words: 3, characters: 1234 };
  await sections.load("manuscript");
  delete LISTS.ja[0].length;
  assert.equal(tabs.querySelector('option:not([value="*"])').textContent, "1. Introduction · 1,234 characters");
});

test("the length in the list goes along with the writing", async () => {
  const { sections, tabs } = await japanese();
  sections.typed("% 注。\n\\section{節}\n夜も測った。");
  assert.equal(tabs.querySelector('option:not([value="*"])').textContent, "1. Introduction · 6 characters");
});

test("the mouse is told both numbers", async () => {
  const { sections, tabs } = await japanese();
  sections.typed("We measured 5\\% of it.");
  assert.equal(tabs.querySelector("select").title, "Section: 17 characters, 5 words");
});

const { load } = page();
const { askedByAddress, countsCharacters } = load("./paper-language");

test("an address names a section and a language of the text", () => {
  const asked = askedByAddress("?project=17&section=methods&document=revision&text_lang=ja");
  assert.deepEqual({ ...asked }, { section: "methods", document: "revision", language: "ja" });
});

test("the language of the host's page is not the one of the text", () => {
  assert.equal(askedByAddress("?lang=ja").language, "");
});

test("Japanese and Chinese are counted in characters", () => {
  assert.deepEqual(["ja", "zh-Hans", "en", "jam", ""].map(countsCharacters), [true, true, false, false, false]);
});
