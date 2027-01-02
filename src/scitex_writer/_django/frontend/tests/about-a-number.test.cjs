// What the page says about a number of the paper, from the sentences the server sends
// (_mcp/handlers/_claim_store.py).
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

function load(lang) {
  const modules = new Map();
  const document = { documentElement: { lang }, querySelector: () => null };
  const window = { document, location: { hostname: "testserver" } };
  const globals = { document, window, location: window.location, console };
  const require = (name) => {
    if (modules.has(name)) return modules.get(name).exports;
    const module = { exports: {} };
    modules.set(name, module);
    const source = fs.readFileSync(path.join(__dirname, "../src", `${name.slice(2)}.ts`), "utf8");
    const options = { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 };
    const code = ts.transpileModule(source, { compilerOptions: options }).outputText;
    vm.runInNewContext(code, { ...globals, module, exports: module.exports, require });
    return module.exports;
  };
  return require("./compile-reasons-i18n");
}

const say = (lang, message) => load(lang).causeText({ cause: "about-a-number", message });

const OTHER =
  "00_shared/claims.json disagrees with the clew store for claim 'auc'; the STORE wins and the file is " +
  "regenerated. Edit claims through writer_claim_add, not the file. The PDF prints 0.83, the file said 0.79";
const EMPTY = "Claim auc in 00_shared/claims.json has no value, so it was not taken over. Register it again with a value.";
const REFUSED =
  "claim 'auc' is in 00_shared/claims.json but NOT imported: The source says 0.83. Register its current value with writer_claim_add.";

for (const [name, lang, message, parts] of [
  ["both numbers, Japanese", "ja", `${OTHER}.`, ["「auc」は、PDF では 0.83、", "claims.json では 0.79 です"]],
  ["both numbers, English", "en", `${OTHER}.`, ["“auc” is 0.83 in the PDF", "was 0.79 in"]],
  ["the place of the kept file is left out", "ja", `${OTHER} (kept in 00_shared/claims.json.pre-clew).`, ["では 0.79 です"]],
  ["a claim without a value", "ja", EMPTY, ["「auc」は claims.json から取り込めなかった"]],
  ["a claim that was refused", "ja", REFUSED, ["「auc」は claims.json から取り込めなかった"]],
]) {
  test(`about a number: ${name}`, () => {
    const { hint } = say(lang, message);
    assert.deepEqual(parts.filter((part) => !hint.includes(part)), [], hint);
  });
}

test("about a number: signs of a formula stand as they are", () => {
  const { hint } = say("en", "x for claim 'p'; y. The PDF prints $p$ < $&$, the file said $1$.");
  assert.ok(hint.startsWith("“p” is $p$ < $&$ in the PDF, and was $1$ in"), hint);
});

test("about a number: a notice of another form keeps the server's words", () => {
  assert.equal(say("ja", "Claim auc: its template does not fit its fields."), null);
});
