/**
 * The page's save queue against a small server that keeps versions as the real
 * one does. Answers are held back until the test lets them go, so slow and
 * out-of-order servers are exact cases, not races.
 */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

function load(name, context = {}) {
  const source = fs.readFileSync(path.join(__dirname, "../src", name), "utf8");
  const compiled = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const sandbox = { exports: {}, console: { error() {} }, setTimeout, ...context };
  vm.runInNewContext(compiled, sandbox);
  return sandbox.exports;
}
const { SaveQueue, FileChangedError, FileBusyError, copyPath } = load("save-queue.ts");
const { BrowserDrafts, removeOldDrafts } = load("draft-store.ts");

const FILE = "a/introduction.tex";
const settle = () => new Promise((resolve) => setImmediate(resolve));

/** Files with versions. `slow`: requests wait in `held` until they are let go. */
class Server {
  constructor(text = "base") {
    this.files = new Map([[FILE, { content: text, version: "v0" }]]);
    this.count = 0;
    this.slow = false;
    this.held = [];
    this.saves = [];
    this.fail = null;
  }
  write(name, content) {
    this.files.set(name, { content, version: `v${++this.count}` });
  }
  text(name = FILE) {
    return this.files.get(name)?.content;
  }
  async pass() {
    if (this.slow) await new Promise((resolve) => this.held.push(resolve));
  }
  async letGo(index = 0) {
    this.held.splice(index, 1)[0]();
    await settle();
  }
  async read(name) {
    await this.pass();
    const file = this.files.get(name);
    return file ? { ...file } : null;
  }
  accept(name, content, version) {
    if (version !== undefined && version !== (this.files.get(name)?.version ?? "none")) {
      throw new FileChangedError({ kind: "person", name: "B" });
    }
    this.write(name, content);
    return this.files.get(name).version;
  }
  async save(name, content, version) {
    this.saves.push({ name, content, version });
    const fail = this.fail;
    this.fail = null;
    await this.pass();
    if (fail === "busy") throw new FileBusyError();
    if (fail === "lost request") throw new TypeError("network");
    const saved = this.accept(name, content, version);
    if (fail === "lost answer") throw new TypeError("timeout");
    return saved;
  }
}

/** localStorage, which every page of one browser shares. */
class Storage {
  constructor(full = false) {
    this.items = new Map();
    this.full = full;
  }
  get length() {
    return this.items.size;
  }
  key(index) {
    return [...this.items.keys()][index] ?? null;
  }
  getItem(key) {
    return this.items.get(key) ?? null;
  }
  setItem(key, value) {
    if (this.full) throw new Error("full");
    this.items.set(key, value);
  }
  removeItem(key) {
    this.items.delete(key);
  }
}

async function page(server, storage = new Storage(), person = "A") {
  const seen = { states: [], conflicts: [], newer: [] };
  const queue = new SaveQueue(
    server,
    new BrowserDrafts(person, "project", () => storage),
    {
      onState: (state) => seen.states.push(state),
      onConflict: (conflict) => seen.conflicts.push(conflict),
      onNewerText: (text) => seen.newer.push(text),
    },
    async () => {},
  );
  const opened = await queue.open(FILE);
  return { queue, seen, storage, opened };
}

test("a save names the version the last answer gave", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  // Act
  for (const text of ["one", "two", "three"]) {
    queue.typed(text);
    await queue.flush();
  }
  // Assert
  assert.deepEqual(server.saves.map((save) => save.version), ["v0", "v1", "v2"]);
});

test("text typed while a save is on its way waits and is saved after it", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  server.slow = true;
  queue.typed("one");
  const first = queue.flush();
  await settle();
  // Act
  queue.typed("one two");
  const second = queue.flush();
  await settle();
  const onTheWay = server.held.length;
  await server.letGo();
  await server.letGo();
  await Promise.all([first, second]);
  // Assert
  assert.deepEqual([onTheWay, server.text(), queue.inConflict], [1, "one two", false]);
});

test("many saves asked for during one slow save become one", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  server.slow = true;
  queue.typed("0");
  const all = [queue.flush()];
  await settle();
  // Act
  for (let key = 1; key <= 20; key++) {
    queue.typed(String(key));
    all.push(queue.flush());
  }
  await server.letGo();
  await server.letGo();
  await Promise.all(all);
  // Assert
  assert.deepEqual(server.saves.map((save) => save.content), ["0", "20"]);
});

test("text typed during a save is not called saved", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen } = await page(server);
  server.slow = true;
  queue.typed("one");
  const saved = queue.flush();
  await settle();
  // Act
  queue.typed("one two");
  await server.letGo();
  await saved;
  // Assert
  assert.equal(seen.states.at(-1), "saving");
});

test("a single author with a random server is never refused and loses nothing", async () => {
  // Arrange
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const server = new Server("");
  const { queue, seen } = await page(server);
  let text = "";
  // Act
  for (let key = 0; key < 2000; key++) {
    text += String.fromCharCode(97 + (key % 26));
    queue.typed(text);
    if (random() < 0.3) server.fail = ["busy", "lost request", "lost answer"][key % 3];
    if (random() < 0.4) void queue.flush();
    if (random() < 0.1) void queue.look();
    if (random() < 0.5) await settle();
  }
  server.fail = null;
  await queue.flush();
  await queue.flush();
  // Assert
  assert.deepEqual([seen.conflicts.length, server.text()], [0, text]);
});

test("a save whose answer was lost is recognised as the own one", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen } = await page(server);
  server.fail = "lost answer";
  queue.typed("one");
  await queue.flush();
  // Act
  queue.typed("one two");
  await queue.flush();
  // Assert
  assert.deepEqual([server.text(), seen.conflicts.length], ["one two", 0]);
});

test("a given up save that arrives after the next one is refused by the server", async () => {
  // Arrange: "one" got no answer and is still on its way
  const server = new Server();
  const { queue } = await page(server);
  server.fail = "lost request";
  queue.typed("one");
  await queue.flush();
  queue.typed("one two");
  await queue.flush();
  // Act
  assert.throws(() => server.accept(FILE, "one", "v0"), { name: "FileChangedError" });
  queue.typed("one two three");
  await queue.flush();
  // Assert
  assert.equal(server.text(), "one two three");
});

test("a given up save that arrives before the next one does not stop saving", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen } = await page(server);
  server.fail = "lost request";
  queue.typed("one");
  await queue.flush();
  // Act
  server.accept(FILE, "one", "v0");
  queue.typed("one two");
  await queue.flush();
  // Assert
  assert.deepEqual([server.text(), seen.conflicts.length], ["one two", 0]);
});

test("a busy file is tried again", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  server.fail = "busy";
  // Act
  queue.typed("one");
  await queue.flush();
  // Assert
  assert.equal(server.text(), "one");
});

test("somebody else's text is not overwritten", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  server.write(FILE, "theirs");
  // Act
  queue.typed("mine");
  await queue.flush();
  // Assert
  assert.equal(server.text(), "theirs");
});

test("after a refusal nothing is saved by itself", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  server.write(FILE, "theirs");
  queue.typed("mine");
  await queue.flush();
  const before = server.saves.length;
  // Act
  queue.typed("mine and more");
  await queue.flush();
  // Assert
  assert.equal(server.saves.length, before);
});

test("the refusal says who and that the text is kept", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen } = await page(server);
  server.write(FILE, "theirs");
  // Act
  queue.typed("mine");
  await queue.flush();
  // Assert
  assert.deepEqual(JSON.parse(JSON.stringify(seen.conflicts)), [
    { gone: false, changedBy: { kind: "person", name: "B" }, kept: true },
  ]);
});

test("a browser that keeps nothing is not said to keep the text", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen } = await page(server, new Storage(true));
  server.write(FILE, "theirs");
  // Act
  queue.typed("mine");
  await queue.flush();
  // Assert
  assert.equal(seen.conflicts[0].kept, false);
});

test("what is typed after a refusal is there again when the file is opened anew", async () => {
  // Arrange
  const server = new Server();
  const { queue, storage } = await page(server);
  server.write(FILE, "theirs");
  queue.typed("mine");
  await queue.flush();
  queue.typed("mine and more");
  // Act
  const { opened } = await page(server, storage);
  // Assert
  assert.deepEqual({ ...opened }, { content: "mine and more", restored: false, conflict: true });
});

test("two pages of one browser do not lose each other's kept text", async () => {
  // Arrange
  const server = new Server();
  const a = await page(server);
  const b = await page(server, a.storage);
  b.queue.typed("theirs");
  await b.queue.flush();
  a.queue.typed("mine");
  await a.queue.flush();
  // Act
  b.queue.typed("theirs too");
  await b.queue.flush();
  // Assert
  assert.equal((await page(server, a.storage)).opened.content, "mine");
});

/** A types, nothing is saved, and the text is left in the browser. */
async function leftBy(person, server = new Server()) {
  const { queue, storage } = await page(server, new Storage(), person);
  queue.typed(`unsaved text of ${person}`);
  queue.keepUnsaved();
  return { server, storage };
}

test("another person is not shown the text", async () => {
  // Arrange
  const { server, storage } = await leftBy("A");
  // Act
  const { opened } = await page(server, storage, "B");
  // Assert
  assert.deepEqual({ ...opened }, { content: "base", restored: false, conflict: false });
});

test("another person does not save the text", async () => {
  // Arrange
  const { server, storage } = await leftBy("A");
  const { queue } = await page(server, storage, "B");
  // Act
  await queue.flush();
  // Assert
  assert.deepEqual([server.text(), server.saves.length], ["base", 0]);
});

test("the text is still there after another person wrote, was refused and decided", async () => {
  // Arrange
  const { server, storage } = await leftBy("A");
  const b = await page(server, storage, "B");
  b.queue.typed("one");
  await b.queue.flush();
  server.write(FILE, "theirs");
  b.queue.typed("two");
  await b.queue.flush();
  await b.queue.takeTheirs();
  // Act
  const { opened } = await page(server, storage, "A");
  // Assert
  assert.equal(opened.content, "unsaved text of A");
});

test("without knowing who is signed in nothing is kept", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen, storage } = await page(server, new Storage(), "");
  server.write(FILE, "theirs");
  // Act
  queue.typed("mine");
  await queue.flush();
  // Assert
  assert.deepEqual([seen.conflicts[0].kept, storage.length], [false, 0]);
});

test("without knowing who is signed in nothing is shown", async () => {
  // Arrange
  const { server, storage } = await leftBy("A");
  storage.setItem(
    'writer-unsaved:["","project","a/introduction.tex"]:x',
    JSON.stringify({ text: "somebody's", version: "v0", sent: [], at: 1 }),
  );
  // Act
  const { opened } = await page(server, storage, "");
  // Assert
  assert.equal(opened.content, "base");
});

const DAY = 24 * 60 * 60 * 1000;

test("texts older than seven days go, whoever they belong to", () => {
  // Arrange
  const storage = new Storage();
  const age = (days) => ({ text: "x", sent: [], at: 100 * DAY - days * DAY });
  for (const person of ["A", "B"]) {
    const drafts = new BrowserDrafts(person, "project", () => storage);
    drafts.keep("old.tex", age(7.1));
    drafts.keep("new.tex", age(6.9));
  }
  // Act
  removeOldDrafts(() => storage, () => 100 * DAY);
  // Assert
  const left = [...storage.items.keys()].map((key) => key.split('"').filter((_, i) => i % 2));
  assert.deepEqual(left, [["A", "project", "new.tex"], ["B", "project", "new.tex"]]);
});

test("a text stored without a person goes at once, and other settings stay", () => {
  // Arrange
  const storage = new Storage();
  const text = JSON.stringify({ text: "x", sent: [], at: 100 * DAY });
  storage.setItem('writer-unsaved:["project","a/introduction.tex"]:x', text);
  storage.setItem("stx-theme", "light");
  // Act
  removeOldDrafts(() => storage, () => 100 * DAY);
  // Assert
  assert.deepEqual([...storage.items.keys()], ["stx-theme"]);
});

test("a browser that allows no storage does not stop the editor", () => {
  // Arrange
  const refused = () => {
    throw new Error("denied");
  };
  // Act
  const clean = () => removeOldDrafts(refused);
  // Assert
  assert.doesNotThrow(clean);
});

test("text left unsaved is shown again and can be saved", async () => {
  // Arrange
  const server = new Server();
  const { queue, storage } = await page(server);
  queue.typed("unsaved");
  queue.keepUnsaved();
  // Act
  const again = await page(server, storage);
  await again.queue.flush();
  // Assert
  assert.deepEqual([again.opened.restored, server.text(), storage.length], [true, "unsaved", 0]);
});

test("with nothing typed the newer text is shown by itself", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen } = await page(server);
  server.write(FILE, "theirs");
  // Act
  await queue.look();
  // Assert
  assert.deepEqual([seen.newer, seen.conflicts.length], [["theirs"], 0]);
});

test("the next save after that is based on the newer text", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  server.write(FILE, "theirs");
  await queue.look();
  // Act
  queue.typed("theirs and mine");
  await queue.flush();
  // Assert
  assert.equal(server.text(), "theirs and mine");
});

test("a key pressed while looking keeps the own text", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen } = await page(server);
  server.write(FILE, "theirs");
  server.slow = true;
  const looked = queue.look();
  await settle();
  // Act
  queue.typed("mine");
  await server.letGo();
  await looked;
  // Assert
  assert.deepEqual([seen.newer.length, seen.conflicts.length], [0, 1]);
});

test("looking during an own slow save does not take it for somebody else's", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen } = await page(server);
  server.slow = true;
  queue.typed("one");
  const saved = queue.flush();
  const looked = queue.look();
  await settle();
  // Act
  await server.letGo();
  await server.letGo();
  await Promise.all([saved, looked]);
  // Assert
  assert.deepEqual([seen.newer.length, seen.conflicts.length], [0, 0]);
});

test("a copy gets the next free name, and theirs is shown", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen } = await page(server);
  server.write("a/introduction (2).tex", "an older copy");
  server.write(FILE, "theirs");
  queue.typed("mine");
  await queue.flush();
  // Act
  const copy = await queue.keepCopy();
  // Assert
  assert.deepEqual(
    [copy, server.text(copy), server.text(), seen.newer],
    ["a/introduction (3).tex", "mine", "theirs", ["theirs"]],
  );
});

test("a copy whose answer was lost is not made twice", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  server.write(FILE, "theirs");
  queue.typed("mine");
  await queue.flush();
  server.fail = "lost answer";
  await assert.rejects(queue.keepCopy());
  // Act
  const copy = await queue.keepCopy();
  // Assert
  assert.deepEqual([copy, server.files.size], ["a/introduction (2).tex", 2]);
});

test("a copy that cannot be saved leaves the own text where it is", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen } = await page(server);
  server.write(FILE, "theirs");
  queue.typed("mine");
  await queue.flush();
  server.fail = "lost request";
  // Act
  await assert.rejects(queue.keepCopy());
  // Assert
  assert.deepEqual([queue.inConflict, seen.newer.length], [true, 0]);
});

test("taking theirs forgets the own text", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen, storage } = await page(server);
  server.write(FILE, "theirs");
  queue.typed("mine");
  await queue.flush();
  // Act
  await queue.takeTheirs();
  // Assert
  assert.deepEqual([seen.newer, storage.length], [["theirs"], 0]);
});

test("the text put together from both is saved on the newest version", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  server.write(FILE, "theirs");
  queue.typed("mine");
  await queue.flush();
  const theirs = await queue.theirs();
  // Act
  await queue.saveOn(theirs, "theirs and mine");
  // Assert
  assert.deepEqual([server.text(), queue.inConflict], ["theirs and mine", false]);
});

test("a third change during the comparison is not overwritten either", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  server.write(FILE, "theirs");
  queue.typed("mine");
  await queue.flush();
  const theirs = await queue.theirs();
  server.write(FILE, "theirs, once more");
  // Act
  await queue.saveOn(theirs, "theirs and mine");
  // Assert
  assert.deepEqual([server.text(), queue.inConflict], ["theirs, once more", true]);
});

test("a file that was deleted is not made again without being asked", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen } = await page(server);
  server.files.delete(FILE);
  // Act
  queue.typed("mine");
  await queue.flush();
  // Assert
  assert.deepEqual([server.text(), seen.conflicts[0].gone], [undefined, true]);
});

test("a deleted file can be saved again", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  server.files.delete(FILE);
  queue.typed("mine");
  await queue.flush();
  // Act
  await queue.saveOn(null, "mine");
  // Assert
  assert.equal(server.text(), "mine");
});

test("a failed save is not called saved, and the text is kept", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen, storage } = await page(server);
  server.fail = "lost request";
  // Act
  queue.typed("one");
  await queue.flush();
  // Assert
  assert.deepEqual([seen.states.at(-1), storage.length], ["error", 1]);
});

test("a server that gives no versions is saved to as before", async () => {
  // Arrange
  const server = new Server();
  server.files.get(FILE).version = undefined;
  server.accept = (name, content) => void server.files.set(name, { content });
  const { queue } = await page(server);
  // Act
  queue.typed("one");
  await queue.flush();
  // Assert
  assert.equal(server.text(), "one");
});

test("the copy's number goes before the ending", () => {
  // Arrange
  const names = ["a/b.c/introduction.tex", "notes"];
  // Act
  const copies = names.map((name) => copyPath(name, 2));
  // Assert
  assert.deepEqual(copies, ["a/b.c/introduction (2).tex", "notes (2)"]);
});
