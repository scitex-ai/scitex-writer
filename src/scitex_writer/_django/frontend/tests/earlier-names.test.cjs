/** A person has another name for the browser than before: what lies there under the old one is found. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/draft-store.ts"), "utf8");
const sandbox = { exports: {}, window: {}, require(name) {
  const dependency = { exports: {}, window: {} };
  vm.runInNewContext(ts.transpileModule(fs.readFileSync(path.join(__dirname, "../src", `${name.slice(2)}.ts`), "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText, dependency);
  return dependency.exports;
} };
vm.runInNewContext(
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText,
  sandbox,
);
const { BrowserDrafts, bringOverDrafts, removeOldDrafts } = sandbox.exports;

/** What a browser keeps, with room for so many letters. */
class Kept {
  constructor(room = Infinity) {
    this.all = new Map();
    this.room = room;
  }
  get length() {
    return this.all.size;
  }
  key(at) {
    return [...this.all.keys()][at] ?? null;
  }
  getItem(key) {
    return this.all.get(key) ?? null;
  }
  setItem(key, value) {
    const others = [...this.all].filter(([other]) => other !== key);
    const used = others.reduce((sum, [one, text]) => sum + one.length + text.length, 0);
    if (used + key.length + value.length > this.room) throw new Error("QuotaExceededError");
    this.all.set(key, value);
  }
  removeItem(key) {
    this.all.delete(key);
  }
}

const PATH = "introduction.tex";
const draft = (text, at = Date.now()) => ({ text, version: "1", at, typedAt: at, sent: [] });
const pageOf = (storage, person, earlier) => new BrowserDrafts(person, "paper", () => storage, earlier);
const texts = (storage) => [...storage.all.values()].map((kept) => JSON.parse(kept).text);

function browserWith(person, text = "Kept.", room) {
  const storage = new Kept(room);
  pageOf(storage, person).keep(PATH, draft(text));
  return storage;
}

test("unsaved words under an earlier name are asked about", () => {
  const storage = browserWith("old");
  bringOverDrafts("new", ["old"], () => storage);
  assert.deepEqual([...pageOf(storage, "new").asked(PATH)].map(({ text }) => text), ["Kept."]);
});

test("they are not saved by themselves", async () => {
  const storage = browserWith("old");
  bringOverDrafts("new", ["old"], () => storage);
  assert.equal(await pageOf(storage, "new").latest(PATH), null);
});

test("words of a shared text come along with all that belongs to them", () => {
  const storage = new Kept();
  pageOf(storage, "old").keepShared(PATH, { ...draft("Kept."), room: "r", state: "s", began: "B" });
  bringOverDrafts("new", ["old"], () => storage);
  const [{ room, state, began }] = pageOf(storage, "new").asked(PATH);
  assert.deepEqual([room, state, began], ["r", "s", "B"]);
});

test("words that were asked about already are still asked about", () => {
  const storage = browserWith("oldest");
  bringOverDrafts("old", ["oldest"], () => storage);
  bringOverDrafts("new", ["old"], () => storage);
  assert.equal(pageOf(storage, "new").asked(PATH).length, 1);
});

test("another person at the same browser is shown nothing", () => {
  const storage = browserWith("old");
  bringOverDrafts("somebody", ["somebody before"], () => storage);
  assert.deepEqual([pageOf(storage, "somebody").asked(PATH).length, texts(storage)], [0, ["Kept."]]);
});

test("without earlier names everything stays where it is", () => {
  const storage = browserWith("me");
  const before = [...storage.all];
  bringOverDrafts("me", [], () => storage);
  assert.deepEqual([...storage.all], before);
});

test("who is not known brings nothing over", async () => {
  const storage = browserWith("old");
  bringOverDrafts("", ["old"], () => storage);
  assert.equal((await pageOf(storage, "old").latest(PATH)).text, "Kept.");
});

const LONG = "Kept words. ".repeat(20);
const FULL = "a much longer name than before";

/** Under the old name there is room for them, and nowhere else. */
function fullBrowser() {
  const storage = browserWith("old", LONG);
  const [[key, text]] = [...storage.all];
  storage.room = key.length + text.length;
  return storage;
}

test("a full browser: the words stay where they are", () => {
  const storage = fullBrowser();
  const before = [...storage.all];
  bringOverDrafts(FULL, ["old"], () => storage);
  assert.deepEqual([...storage.all], before);
});

test("a full browser: they are asked about all the same", () => {
  const storage = fullBrowser();
  bringOverDrafts(FULL, ["old"], () => storage);
  assert.deepEqual([...pageOf(storage, FULL, ["old"]).asked(PATH)].map(({ text }) => text), [LONG]);
});

test("the old copy goes only when the new one is there", () => {
  const storage = browserWith("old");
  const order = [];
  const [set, remove] = [storage.setItem.bind(storage), storage.removeItem.bind(storage)];
  storage.setItem = (key, value) => (set(key, value), order.push("stored"));
  storage.removeItem = (key) => (order.push("removed"), remove(key));
  bringOverDrafts("new", ["old"], () => storage);
  assert.deepEqual(order, ["stored", "removed"]);
});

test("the clock alone takes no old words, under whatever name", async () => {
  const storage = new Kept();
  const longAgo = Date.now() - 30 * 24 * 60 * 60 * 1000;
  for (const person of ["old", "somebody"]) pageOf(storage, person).keep(PATH, draft(person, longAgo));
  await removeOldDrafts(() => storage, Date.now, async () => new Set());
  assert.deepEqual(texts(storage), ["old", "somebody"]);
});
