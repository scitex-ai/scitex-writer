/** Where proposals stand in the text, and that a taken one is written once or not at all. */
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

/** A page of plain strings; `meanwhile` is what the text becomes during the question. */
function page(text, { meanwhile = text, writes = true } = {}) {
  const done = [];
  return {
    done,
    settled: async () => void done.push("saved"),
    decide: async (_id, decision) => void done.push(decision),
    text: () => meanwhile,
    write: (from, to, words) => {
      if (writes) done.push(meanwhile.slice(0, from) + words + meanwhile.slice(to));
      return writes;
    },
  };
}

test("taking saves first, asks, and then writes the words", async () => {
  const open = page("One old word.");
  await places.take(proposal("old", "new"), open);
  assert.deepEqual(open.done, ["saved", "take", "One new word."]);
});

test("a paragraph that changed during the question opens the proposal again", async () => {
  const open = page("One old word.", { meanwhile: "One other word." });
  await places.take(proposal("old", "new"), open);
  assert.deepEqual(open.done, ["saved", "take", "reopen"]);
});

test("another section opened during the question: nothing is written into it", async () => {
  const open = page("One old word.", { meanwhile: null });
  const taken = await places.take(proposal("old", "new"), open);
  assert.deepEqual([taken, open.done], [false, ["saved", "take", "reopen"]]);
});

test("an edit the editor refuses opens the proposal again", async () => {
  const open = page("One old word.", { writes: false });
  await places.take(proposal("old", "new"), open);
  assert.deepEqual(open.done, ["saved", "take", "reopen"]);
});

test("a server that says no: nothing is written", async () => {
  const open = page("One old word.");
  open.decide = async () => Promise.reject(new Error("missing_source"));
  await places.take(proposal("old", "new"), open).catch(() => undefined);
  assert.deepEqual(open.done, ["saved"]);
});

/** The server keeps the yes, but its answer does not arrive. */
async function lostAnswer(error) {
  const open = page("One old word.");
  let state = "pending";
  open.decide = async (_id, decision) => {
    state = decision === "take" ? "accept" : "pending";
    if (decision === "take") throw error;
  };
  await places.take(proposal("old", "new"), open).catch(() => undefined);
  return { state, written: open.done.slice(1) };
}

test("the answer to 'take' is lost on the way: the question stands again", async () => {
  assert.deepEqual(await lostAnswer(new TypeError("network")), { state: "pending", written: [] });
});

test("an error page of a gateway is no answer either", async () => {
  const error = Object.assign(new Error("504"), { status: 504, body: {} });
  assert.deepEqual(await lostAnswer(error), { state: "pending", written: [] });
});

test("a worded no of the server is not asked again", async () => {
  const open = page("One old word.");
  open.decide = async (_id, decision) => {
    open.done.push(decision);
    throw Object.assign(new Error("409"), { status: 409, body: { error: "already decided" } });
  };
  await places.take(proposal("old", "new"), open).catch(() => undefined);
  assert.deepEqual(open.done, ["saved", "take"]);
});
