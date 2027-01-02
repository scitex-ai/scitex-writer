/** Where proposals stand in the text. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

function load(name) {
  const source = fs.readFileSync(path.join(__dirname, `../src/${name}.ts`), "utf8");
  const exports = {};
  vm.runInNewContext(
    ts.transpileModule(source, {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
    }).outputText,
    { exports, Intl, require: (wanted) => load(wanted.replace("./", "")) },
  );
  return exports;
}
const places = load("proposed-places");
const plain = (value) => JSON.parse(JSON.stringify(value));
const FILE = "results.tex";
const proposal = (before, after, more = {}) => ({ id: before, path: FILE, before, after, state: "pending", ...more });

test("the words that go out stand where they are in the text", () => {
  const text = "One.\nThe mice rested.\n";
  const [place] = places.placesOf(text, FILE, [proposal("The mice rested.", "The rats rested.")]).places;
  assert.deepEqual(plain(place.marks), [
    { kind: "gone", from: 9, to: 13, text: "mice" },
    { kind: "new", from: 13, to: 13, text: "rats" },
  ]);
});

test("the proposals come in the order of the text", () => {
  const found = places.placesOf("a b", FILE, [proposal("b", "c"), proposal("a", "d")]).places;
  assert.deepEqual(plain(found.map(({ proposal: { id } }) => id)), ["a", "b"]);
});

test("another section and a decided proposal are not shown", () => {
  const others = [proposal("a", "b", { path: "methods.tex" }), proposal("a", "b", { state: "reject" })];
  assert.deepEqual(plain(places.placesOf("a", FILE, others)), { places: [], lost: 0 });
});

test("a proposal whose paragraph changed is counted, not hidden in silence", () => {
  assert.equal(places.placesOf("new text", FILE, [proposal("old", "b")]).lost, 1);
});
