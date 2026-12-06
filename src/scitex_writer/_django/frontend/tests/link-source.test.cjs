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
