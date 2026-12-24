// "Link to source": the number -> claim dialog (src/link-source.ts).
// Real TypeScript source, real DOM (jsdom); the claim API is a recorded fake
// standing in for POST api/claims, because the dialog's contract IS the body
// it sends and what it does with the answer.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");
const { JSDOM } = require("jsdom");

const source = fs.readFileSync(path.join(__dirname, "../src/link-source.ts"), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;

function load() {
  const context = { exports: {} };
  vm.runInNewContext(compiled, context);
  return context.exports;
}

const lib = load();

test("parseNumber reads plain, signed, grouped, exponent and percent numbers", () => {
  assert.deepEqual(
    ["0.91", "-1.5", "1,234", "2.5e-3", "87.5%", "n = 12 subjects", "none"].map((t) =>
      JSON.parse(JSON.stringify(lib.parseNumber(t))),
    ),
    [
      { value: 0.91 },
      { value: -1.5 },
      { value: 1234 },
      { value: 0.0025 },
      { value: 87.5, unit: "%" },
      { value: 12 },
      null,
    ],
  );
});

test("suggestClaimName uses the file stem and avoids taken names", () => {
  assert.deepEqual(
    [
      lib.suggestClaimName("results/test-accuracy.json"),
      lib.suggestClaimName("results/acc.csv", ["acc"]),
    ],
    ["test_accuracy", "acc_2"],
  );
});

test("validClaimName accepts identifiers only", () => {
  assert.deepEqual(
    ["acc", "acc_2", "2acc", "a b", "a}"].map(lib.validClaimName),
    [true, true, false, false, false],
  );
});

test("buildClaimBody sends a value claim bound to the source file and position", () => {
  const body = lib.buildClaimBody("acc", { value: 87.5, unit: "%" }, "results/acc.json", {
    selectedText: "87.5%",
    texFile: "01_manuscript/contents/results.tex",
    lineNumber: 12,
  });
  assert.deepEqual(JSON.parse(JSON.stringify(body)), {
    claim_id: "acc",
    claim_type: "value",
    value: { value: 87.5, unit: "%" },
    output_file: "results/acc.json",
    tex_file: "01_manuscript/contents/results.tex",
    line_number: 12,
  });
});

test("claimMarkup is the \\vclaim macro", () => {
  assert.equal(lib.claimMarkup("acc"), "\\vclaim{acc}");
});

function dom() {
  const window = new JSDOM("<!doctype html><body></body>").window;
  return window.document;
}

function submit(doc) {
  const form = doc.querySelector(".link-source-form");
  form.dispatchEvent(new doc.defaultView.Event("submit", { cancelable: true }));
}

const tick = () => new Promise((resolve) => setTimeout(resolve, 0));

test("dialog prefills the selected number and lists project files", async () => {
  const doc = dom();
  lib.openLinkSourceDialog(doc, { selectedText: " 0.91 " }, {
    listSources: async () => ["results/acc.json", "results/loss.csv"],
    addClaim: async () => ({ success: true }),
  });
  await tick();
  const options = [...doc.querySelectorAll("#link-source-files option")].map((o) => o.value);
  assert.deepEqual(
    [doc.querySelector('input[name="value"]').value, options],
    ["0.91", ["results/acc.json", "results/loss.csv"]],
  );
});

test("Link registers the claim and resolves with its name", async () => {
  const doc = dom();
  const sent = [];
  const done = lib.openLinkSourceDialog(
    doc,
    { selectedText: "0.91", texFile: "01_manuscript/contents/results.tex", lineNumber: 3 },
    {
      listSources: async () => [],
      addClaim: async (body) => {
        sent.push(body);
        return { success: true, claim_id: body.claim_id };
      },
    },
  );
  const sourceInput = doc.querySelector('input[name="source"]');
  sourceInput.value = "results/acc.json";
  sourceInput.dispatchEvent(new doc.defaultView.Event("input"));
  submit(doc);
  const name = await done;
  assert.deepEqual(
    [name, sent[0].claim_id, sent[0].output_file, doc.querySelector("dialog")],
    ["acc", "acc", "results/acc.json", null],
  );
});

test("a refused claim keeps the dialog open and shows the reason", async () => {
  const doc = dom();
  lib.openLinkSourceDialog(doc, { selectedText: "0.91" }, {
    listSources: async () => [],
    addClaim: async () => ({ success: false, error: "No claim store is configured" }),
  });
  doc.querySelector('input[name="source"]').value = "results/acc.json";
  doc.querySelector('input[name="name"]').value = "acc";
  submit(doc);
  await tick();
  await tick();
  const error = doc.querySelector(".link-source-error");
  assert.deepEqual(
    [error.hidden, error.textContent, Boolean(doc.querySelector("dialog"))],
    [false, "No claim store is configured", true],
  );
});

test("Cancel resolves null without registering anything", async () => {
  const doc = dom();
  let calls = 0;
  const done = lib.openLinkSourceDialog(doc, { selectedText: "0.91" }, {
    listSources: async () => [],
    addClaim: async () => {
      calls += 1;
      return { success: true };
    },
  });
  doc.querySelector(".link-source-cancel").click();
  assert.deepEqual([await done, calls], [null, 0]);
});

/** What is linked when `chosen` is selected at its last place in `line`. */
function extended(line, chosen) {
  const start = line.lastIndexOf(chosen);
  const range = lib.wholeNumbers(line, start, start + chosen.length);
  return line.slice(range.start, range.end);
}

for (const [line, chosen, whole] of [
  ["was 31.9 years.", "31", "31.9"],
  ["was 31.9 years.", "9", "31.9"],
  ["was 31.9 years", ".", "31.9"],
  ["was 31.9.", "31", "31.9"],
  ["cost 1,234.5 yen", "234", "1,234.5"],
  ["slope $-0.02$ per day", "02", "-0.02"],
  ["slope \u22120.02 per day", "0", "\u22120.02"],
  ["p = 1.2e-3 here", "2", "1.2e-3"],
  ["p = 0.021, n = 5", "021", "0.021"],
  ["from 3--5 days", "5", "5"],
  ["from 3-51 days", "1", "51"],
  ["see Fig. 3a", "3", "3"],
  ["version 1.2.3", "2", "2"],
  ["was 31.9 years.", "31.9 years", "31.9 years"],
]) {
  test(`selecting "${chosen}" in "${line}" links "${whole}"`, () => {
    const linked = extended(line, chosen);
    assert.equal(linked, whole);
  });
}

const quiet = { listSources: async () => [], addClaim: async () => ({ success: true }) };

for (const [text, typed, said] of [
  ["31.9", null, null],
  ["1,234.5", null, null],
  ["31.9", "31", "The text says \u201c31.9\u201d. It will be replaced by 31."],
  ["31.90", null, "The text says \u201c31.90\u201d. It will be replaced by 31.9."],
  ["n = 12 subjects", null, "The text says \u201cn = 12 subjects\u201d. It will be replaced by 12."],
]) {
  test(`"${text}" with the value ${typed ?? "as read"} says ${said ? "what changes" : "nothing"}`, () => {
    const doc = dom();
    lib.openLinkSourceDialog(doc, { selectedText: text }, quiet);
    if (typed) {
      const value = doc.querySelector('input[name="value"]');
      value.value = typed;
      value.dispatchEvent(new doc.defaultView.Event("input"));
    }
    const note = doc.querySelector(".link-source-note");
    assert.equal(note.hidden ? null : note.textContent, said);
  });
}

/** The dialog after linking 0.91 with an answer that carries `notices`. */
async function linkedWith(notices, lang = "en") {
  const doc = dom();
  doc.documentElement.lang = lang;
  const done = lib.openLinkSourceDialog(doc, { selectedText: "0.91" }, {
    listSources: async () => [],
    addClaim: async () => ({ success: true, notices }),
  });
  doc.querySelector('input[name="source"]').value = "results/acc.json";
  doc.querySelector('input[name="name"]').value = "acc";
  submit(doc);
  return { doc, name: await done };
}

const UNPROVEN = ["acc: This claim will be registered as NO_LINEAGE and rejected by `clew verify --strict`."];

for (const [lang, said] of [
  ["en", "Linked. The link cannot be proven yet, because no computation is recorded behind results/acc.json."],
  ["ja", "つなぎました。results/acc.json を作った計算の記録がないため、このつながりはまだ証明できません。"],
]) {
  test(`a link that cannot be proven yet is said to the author (${lang})`, async () => {
    const { doc } = await linkedWith(UNPROVEN, lang);
    assert.equal(doc.querySelector(".link-source-done p").textContent, said);
  });
}

test("the number is replaced while that sentence is still shown", async () => {
  const { name } = await linkedWith(UNPROVEN);
  assert.equal(name, "acc");
});

test("that sentence is closed with one button", async () => {
  const { doc } = await linkedWith(UNPROVEN);
  doc.querySelector(".link-source-done button").click();
  assert.equal(doc.querySelector("dialog"), null);
});

test("a link that can be proven closes the dialog at once", async () => {
  const { doc } = await linkedWith([]);
  assert.equal(doc.querySelector("dialog"), null);
});
