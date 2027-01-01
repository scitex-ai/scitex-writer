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
  const sandbox = { exports: {}, console: { error() {} }, setTimeout, require: (other) => load(`${other.slice(2)}.ts`), ...context };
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
  const drafts = new BrowserDrafts(person, "project", () => storage);
  const queue = new SaveQueue(
    server,
    drafts,
    {
      onState: (state) => seen.states.push(state),
      onConflict: (conflict) => seen.conflicts.push(conflict),
      onNewerText: (text) => seen.newer.push(text),
    },
    async () => {},
  );
  const opened = await queue.open(FILE);
  // The texts the person is asked about.
  const asked = () => Array.from(drafts.asked(FILE), ({ text }) => text);
  return { queue, seen, storage, opened, asked };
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

test("what is typed after a refusal is asked about when the file is opened anew", async () => {
  // Arrange
  const server = new Server();
  const { queue, storage } = await page(server);
  server.write(FILE, "theirs");
  queue.typed("mine");
  await queue.flush();
  queue.typed("mine and more");
  // Act
  const { opened, asked } = await page(server, storage);
  // Assert
  assert.deepEqual([opened.content, asked()], ["theirs", ["mine and more"]]);
});

test("a page loaded anew twice does not save over somebody else's text", async () => {
  // Arrange
  const server = new Server();
  const { queue, storage } = await page(server);
  queue.typed("mine");
  queue.keepUnsaved();
  server.write(FILE, "theirs");
  await page(server, storage);
  // Act
  const { queue: last, opened, asked } = await page(server, storage);
  await last.flush();
  // Assert
  assert.deepEqual([server.text(), opened.content, asked()], ["theirs", "theirs", ["mine"]]);
});

test("words written after a load do not touch those that are asked about", async () => {
  // Arrange
  const server = new Server();
  const { queue, storage } = await page(server);
  queue.typed("mine");
  queue.keepUnsaved();
  server.write(FILE, "theirs");
  const next = await page(server, storage);
  // Act
  next.queue.typed("theirs and more");
  await next.queue.flush();
  // Assert
  assert.deepEqual([server.text(), next.asked()], ["theirs and more", ["mine"]]);
});

test("a copy that is asked about is not lost in a browser without room for one more letter", async () => {
  // Arrange: another version is on the server when the page is loaded
  const server = new Server();
  const { queue, storage } = await page(server);
  queue.typed("mine");
  queue.keepUnsaved();
  server.write(FILE, "theirs");
  const size = () => [...storage.items].reduce((sum, [key, value]) => sum + key.length + value.length, 0);
  const room = size();
  const put = storage.setItem.bind(storage);
  storage.setItem = (key, value) => {
    const there = storage.items.get(key);
    const own = there === undefined ? 0 : key.length + there.length;
    if (size() - own + key.length + value.length > room) throw new Error("full");
    put(key, value);
  };
  // Act
  await page(server, storage);
  // Assert
  const texts = [...storage.items.values()].map((kept) => JSON.parse(kept).text);
  assert.deepEqual(texts, ["mine"]);
});

test("a full browser keeps the words alone, and they are asked about", async () => {
  // Arrange
  const server = new Server("a long text ".repeat(100));
  const { queue, storage } = await page(server);
  const put = storage.setItem.bind(storage);
  storage.setItem = (key, value) => {
    if (value.length > 1000) throw new Error("full");
    put(key, value);
  };
  queue.typed("mine");
  // Act
  const kept = queue.keepUnsaved();
  // Assert
  const again = await page(server, storage);
  assert.deepEqual([kept, again.asked()], [true, ["mine"]]);
});

for (const ways of [["load", "load"], ["switch", "switch"], ["switch", "load"], ["load", "switch"]]) {
  test(`a page that comes back to a changed file twice still asks: ${ways}`, async () => {
    // Arrange
    const server = new Server();
    let { queue, storage, asked } = await page(server);
    server.write(FILE, "theirs");
    queue.typed("mine");
    await queue.flush();
    // Act
    let opened;
    for (const way of ways) {
      queue.keepUnsaved();
      if (way === "load") ({ queue, opened, asked } = await page(server, storage));
      else opened = await queue.open(FILE);
    }
    await queue.flush();
    // Assert
    assert.deepEqual([server.text(), opened.content, asked()], ["theirs", "theirs", ["mine"]]);
  });
}

for (const times of [1, 2]) {
  test(`text an earlier build kept is not saved, and the person is asked: opened ${times}x`, async () => {
    // Arrange
    const server = new Server("theirs");
    const storage = new Storage();
    const earlier = { text: "mine", version: "v0", sent: [], at: Date.now() };
    storage.setItem('writer-unsaved:["A","project","a/introduction.tex"]:x', JSON.stringify(earlier));
    for (let n = 1; n < times; n++) await page(server, storage);
    // Act
    const { queue, opened, asked } = await page(server, storage);
    await queue.flush();
    // Assert
    assert.deepEqual([server.text(), opened.content, asked()], ["theirs", "theirs", ["mine"]]);
  });
}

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
  assert.deepEqual((await page(server, a.storage)).asked(), ["mine"]);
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
  assert.deepEqual({ ...opened }, { content: "base", restored: false });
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
  const { opened, asked } = await page(server, storage, "A");
  // Assert: beside the text of now
  assert.deepEqual([opened.content, asked()], ["theirs", ["unsaved text of A"]]);
});

for (const [person, kept] of [["A", true], ["", false]]) {
  test(`whether unsaved text is kept is told: ${kept}`, async () => {
    // Arrange
    const { queue } = await page(new Server(), new Storage(), person);
    // Act
    queue.typed("unsaved");
    // Assert
    assert.equal(queue.keepUnsaved(), kept);
  });
}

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

test("a text stored without a person stays, as other settings do", async () => {
  // Arrange
  const storage = new Storage();
  const text = JSON.stringify({ text: "x", sent: [], at: 100 * DAY });
  storage.setItem('writer-unsaved:["project","a/introduction.tex"]:x', text);
  storage.setItem("stx-theme", "light");
  // Act
  await removeOldDrafts(() => storage, () => 100 * DAY, async () => new Set());
  // Assert
  assert.equal(storage.length, 2);
});

test("a browser that allows no storage does not stop the editor", async () => {
  // Arrange
  const refused = () => {
    throw new Error("denied");
  };
  // Act
  const cleaned = removeOldDrafts(refused, Date.now, async () => new Set());
  // Assert
  await assert.doesNotReject(cleaned);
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

async function compared(server) {
  const { queue, seen } = await page(server);
  queue.typed("mine");
  server.write(FILE, "theirs");
  await queue.flush();
  return { queue, seen, theirs: await queue.theirs() };
}
const COPY = "a/introduction (2).tex";

test("what the own side leaves out is kept beside the file first", async () => {
  // Arrange
  const server = new Server();
  const { queue, theirs } = await compared(server);
  server.saves = [];
  // Act
  const copy = await queue.saveOn(theirs, "mine");
  // Assert
  const saves = server.saves.map(({ name, content }) => [name, content]);
  assert.deepEqual([copy, saves], [COPY, [[COPY, "theirs"], [FILE, "mine"]]]);
});

for (const fail of ["lost request", "lost answer", "busy"]) {
  test(`nothing is replaced when theirs could not be kept: ${fail}`, async () => {
    // Arrange
    const server = new Server();
    const { queue, theirs } = await compared(server);
    server.fail = fail;
    // Act
    await queue.saveOn(theirs, "mine").catch(() => undefined);
    await queue.flush();
    // Assert
    assert.deepEqual([server.text(), queue.inConflict], ["theirs", true]);
  });
}

test("a change after the comparison makes no copy and is asked about", async () => {
  // Arrange
  const server = new Server();
  const { queue, theirs, seen } = await compared(server);
  server.write(FILE, "of a third");
  // Act
  await queue.saveOn(theirs, "mine");
  // Assert
  assert.deepEqual([server.text(), server.text(COPY), seen.conflicts.length], ["of a third", undefined, 2]);
});

test("a change between the copy and the save is not replaced, and the copy has its name", async () => {
  // Arrange
  const server = new Server();
  const { queue, theirs } = await compared(server);
  server.slow = true;
  const saving = queue.saveOn(theirs, "mine");
  await settle();
  await server.letGo(); // it has read
  // Act
  await server.letGo(); // the copy is there
  server.write(FILE, "of a third");
  server.slow = false;
  await server.letGo();
  const copy = await saving;
  // Assert
  assert.deepEqual([server.text(), server.text(COPY), copy, queue.inConflict], ["of a third", "theirs", COPY, true]);
});

test("a copy is made also when every small number is taken", async () => {
  // Arrange
  const server = new Server();
  for (let n = 2; n < 100; n++) server.write(copyPath(FILE, n), `copy ${n}`);
  const { queue, theirs } = await compared(server);
  // Act
  const copy = await queue.saveOn(theirs, "mine");
  // Assert
  assert.deepEqual([/\(\d{14}\)\.tex$/.test(copy), server.text(copy), server.text()], [true, "theirs", "mine"]);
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

test("a file that cannot be read leaves the open one open, and it is saved", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  await queue.open("a/gone.tex").catch(() => undefined);
  // Act
  queue.typed("one");
  await queue.flush();
  // Assert
  assert.equal(server.text(), "one");
});

test("a file that is not wanted any more does not take the open one's place", async () => {
  // Arrange
  const server = new Server();
  server.write("a/methods.tex", "methods");
  const { queue } = await page(server);
  await queue.open("a/methods.tex", () => false);
  // Act
  queue.typed("one");
  await queue.flush();
  // Assert
  assert.deepEqual([server.text(), server.text("a/methods.tex")], ["one", "methods"]);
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

test("what is typed is handed over with the text it began from", async () => {
  // Arrange
  const { queue } = await page(new Server());
  queue.typed("base and more");
  const given = [];
  // Act
  const taken = await queue.handOver((began, typed) => given.push(began, typed) > 0);
  // Assert
  assert.deepEqual([taken, given, queue.isOpen], [true, ["base", "base and more"], false]);
});

test("what met a newer file can still be handed over", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  server.write(FILE, "base of somebody else");
  queue.typed("base and more");
  await queue.flush();
  // Act
  const taken = await queue.handOver(() => true);
  // Assert
  assert.deepEqual([taken, queue.inConflict], [true, false]);
});

test("words of theirs in a text that could not be saved do not count as own", async () => {
  // Arrange: changed once more between the comparison and the save
  const server = new Server();
  const { queue, theirs } = await compared(server);
  server.write(FILE, "theirs, once more");
  // Act
  await queue.saveOn(theirs, "theirs and mine");
  // Assert
  assert.deepEqual([queue.stored, queue.inConflict], ["theirs", true]);
});

test("a text put together in the comparison is handed over by nobody but the person", async () => {
  // Arrange
  const { queue, theirs } = await compared(new Server());
  queue.typedInComparison("theirs and mine", theirs.content);
  // Act
  const taken = await queue.handOver(() => true);
  // Assert
  assert.deepEqual([taken, queue.inConflict, queue.stored], [false, true, "theirs"]);
});

test("who goes back without a change has the own text as before the comparison", async () => {
  // Arrange
  const { queue, theirs } = await compared(new Server());
  const { stored, compared: before } = queue;
  queue.typedInComparison("theirs and mine", theirs.content);
  // Act
  queue.typedInComparison("mine", stored, before);
  const given = [];
  const taken = await queue.handOver((began, typed) => given.push(began, typed) > 0);
  // Assert
  assert.deepEqual([taken, given], [true, ["base", "mine"]]);
});

test("a page loaded anew asks about a text from the comparison, with theirs as its beginning", async () => {
  // Arrange
  const server = new Server();
  const { queue, storage } = await page(server);
  queue.typed("mine");
  server.write(FILE, "theirs");
  await queue.flush();
  queue.typedInComparison("theirs and mine", "theirs");
  // Act
  const again = await page(server, storage);
  // Assert
  assert.deepEqual([server.text(), again.opened.restored, again.asked()], ["theirs", false, ["theirs and mine"]]);
});

test("text that may have arrived already is not handed over", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  server.fail = "lost request";
  queue.typed("base and more");
  await queue.flush();
  // Act
  const taken = await queue.handOver(() => true);
  // Assert
  assert.equal(taken, false);
});

test("what nobody takes stays open", async () => {
  // Arrange
  const { queue } = await page(new Server());
  queue.typed("base and more");
  // Act
  await queue.handOver(() => false);
  // Assert
  assert.deepEqual([queue.isOpen, queue.unsaved], [true, true]);
});

test("a page that is loaded anew while its save is on its way hands nothing over", async () => {
  // Arrange: the save arrives after the page has read the file again
  const server = new Server();
  const { queue, storage } = await page(server);
  queue.typed("base and more");
  server.slow = true;
  void queue.flush();
  await settle();
  queue.keepUnsaved();
  server.slow = false;
  const { queue: again } = await page(server, storage);
  // Act
  const taken = await again.handOver(() => true);
  // Assert
  assert.equal(taken, false);
});

test("what is on its way when the page is loaded anew is saved once", async () => {
  // Arrange
  const server = new Server();
  const { queue, storage } = await page(server);
  queue.typed("base and more");
  server.slow = true;
  void queue.flush();
  await settle();
  queue.keepUnsaved();
  server.slow = false;
  const { queue: again, seen } = await page(server, storage);
  await server.letGo();
  // Act
  await again.flush();
  // Assert
  assert.deepEqual([server.text(), seen.conflicts.length], ["base and more", 0]);
});

test("a save that was refused for certain can still be handed over", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  queue.typed("base and more");
  for (let n = 0; n < 5; n++) server.fail = "busy";
  server.write(FILE, "base of somebody else");
  await queue.flush();
  // Act
  const taken = await queue.handOver(() => true);
  // Assert
  assert.equal(taken, true);
});
