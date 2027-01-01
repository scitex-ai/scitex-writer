/**
 * A typed word is in the browser before the page is left: a process that is
 * killed says no goodbye. Pages here end without one, by not being used again.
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
  const drafts = new BrowserDrafts(person, "project", () => storage, [], async () => new Set());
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
  const asked = () => Array.from(drafts.asked(FILE), ({ text }) => text);
  return { queue, seen, storage, opened, asked };
}

const kept = (storage) => [...storage.items.values()].map((item) => JSON.parse(item).text);

test("a typed word is in the browser although the page was never left", async () => {
  // Arrange
  const { queue, storage } = await page(new Server());
  // Act
  queue.typed("base word");
  await settle();
  // Assert
  assert.deepEqual(kept(storage), ["base word"]);
});

test("a word is offered again after the page was killed during a slow save", async () => {
  // Arrange
  const server = new Server();
  const { queue, storage } = await page(server);
  server.slow = true;
  queue.typed("base word");
  void queue.flush();
  await settle();
  server.slow = false;
  // Act
  const { opened } = await page(server, storage);
  // Assert
  assert.equal(opened.content, "base word");
});

test("a save of an earlier text leaves the later word in the browser", async () => {
  // Arrange
  const server = new Server();
  const { queue, storage } = await page(server);
  server.slow = true;
  queue.typed("one");
  const first = queue.flush();
  await settle();
  queue.typed("one two");
  // Act
  await server.letGo();
  await first.catch(() => undefined);
  await settle();
  // Assert
  assert.deepEqual(kept(storage), ["one two"]);
});

test("once the server has exactly this text nothing stays in the browser", async () => {
  // Arrange
  const { queue, storage } = await page(new Server());
  queue.typed("one");
  await settle();
  // Act
  await queue.flush();
  // Assert
  assert.deepEqual(kept(storage), []);
});

/** A page of a browser that knows which of its pages still live. */
async function tab(server, storage, living) {
  const drafts = new BrowserDrafts("A", "project", () => storage, [], async () => living);
  const queue = new SaveQueue(
    server,
    drafts,
    { onState() {}, onConflict() {}, onNewerText() {} },
    async () => {},
  );
  living.add(drafts.page);
  const opened = await queue.open(FILE);
  const asked = () => Array.from(drafts.asked(FILE), ({ text }) => text);
  return { queue, opened, asked, die: () => living.delete(drafts.page) };
}

test("a second tab does not take the word of a tab that still lives", async () => {
  // Arrange
  const [server, storage, living] = [new Server(), new Storage(), new Set()];
  const first = await tab(server, storage, living);
  first.queue.typed("base word");
  await settle();
  // Act
  const { opened } = await tab(server, storage, living);
  // Assert
  assert.deepEqual([opened.content, kept(storage)], ["base", ["base word"]]);
});

test("of the words of two killed tabs one is shown, and the other is asked about", async () => {
  // Arrange
  const [server, storage, living] = [new Server(), new Storage(), new Set()];
  const dying = [];
  for (const word of ["base one", "base two"]) {
    const { queue, die } = await tab(server, storage, living);
    queue.typed(word);
    await settle();
    dying.push(die);
  }
  dying.forEach((die) => die());
  // Act
  const { queue, opened, asked } = await tab(server, storage, living);
  await queue.flush();
  await queue.offerNext();
  // Assert
  assert.deepEqual([opened.content, ...asked()].sort(), ["base one", "base two"]);
});

test("the second word waits while something is typed that is not saved", async () => {
  // Arrange
  const [server, storage, living] = [new Server(), new Storage(), new Set()];
  const lost = await tab(server, storage, living);
  const { queue } = await tab(server, storage, living);
  lost.queue.typed("base lost");
  await settle();
  lost.die();
  queue.typed("base new");
  // Act
  const next = await queue.offerNext();
  // Assert
  assert.deepEqual([next, kept(storage).includes("base lost")], [null, true]);
});

test("a browser that cannot say which pages live still offers the word", async () => {
  // Arrange
  const [server, storage] = [new Server(), new Storage()];
  const { queue } = await page(server, storage);
  queue.typed("base word");
  await settle();
  const asked = async () => {
    throw new Error("not allowed");
  };
  const drafts = new BrowserDrafts("A", "project", () => storage, [], asked);
  // Act
  const found = await drafts.latest(FILE);
  // Assert
  assert.equal(found?.text, "base word");
});

test("a word that was found but not shown is not forgotten by the next save", async () => {
  // Arrange
  const [server, storage, living] = [new Server(), new Storage(), new Set()];
  const lost = await tab(server, storage, living);
  const { queue } = await tab(server, storage, living);
  lost.queue.typed("base lost");
  await settle();
  lost.die();
  const offered = queue.offerNext();
  queue.typed("base new"); // a key while the browser is asked
  await offered;
  // Act
  await queue.flush();
  // Assert
  assert.deepEqual(kept(storage), ["base lost"]);
});

test("a phrase that is still being converted is kept whole", async () => {
  // Arrange
  const { queue, storage } = await page(new Server());
  queue.typed("睡眠");
  queue.converts(true);
  // Act
  queue.typed("睡眠をそk");
  await settle();
  // Assert
  assert.deepEqual(kept(storage), ["睡眠をそk"]);
});

test("the converted word is kept as soon as it is finished", async () => {
  // Arrange
  const { queue, storage } = await page(new Server());
  queue.converts(true);
  queue.typed("測定");
  // Act
  queue.converts(false);
  // Assert
  assert.deepEqual(kept(storage), ["測定"]);
});

test("a full browser is reported, and nothing is called saved", async () => {
  // Arrange
  const said = [];
  const queue = new SaveQueue(
    new Server(),
    new BrowserDrafts("A", "project", () => new Storage(true)),
    { onState: (state) => said.push(state), onNotKept: () => said.push("not kept") },
    async () => {},
  );
  await queue.open(FILE);
  said.length = 0;
  // Act
  queue.typed("base word");
  await settle();
  // Assert
  assert.deepEqual(said, ["saving", "not kept"]);
});

test("a kept text the server had meanwhile is not asked about after typing on", async () => {
  // Arrange
  const [server, storage, living] = [new Server(), new Storage(), new Set()];
  const before = await tab(server, storage, living);
  before.queue.typed("base word");
  await settle();
  server.write(FILE, "base word"); // the last save of the page that is left arrives
  const { queue } = await tab(server, storage, living); // it still counts as open
  queue.typed("base word and more");
  await queue.flush();
  before.die();
  // Act
  const next = await queue.offerNext();
  // Assert
  assert.deepEqual([next, queue.inConflict, kept(storage)], [null, false, []]);
});

test("a page killed after its save arrived does not ask about its own text", async () => {
  // Arrange
  const server = new Server();
  const { queue, storage } = await page(server);
  server.slow = true;
  queue.typed("one");
  void queue.flush();
  await settle();
  queue.typed("one two");
  await settle();
  server.slow = false;
  server.write(FILE, "one"); // it arrived, and the page did not hear of it
  // Act
  const { opened } = await page(server, storage);
  // Assert
  assert.deepEqual({ ...opened }, { content: "one two", restored: true });
});

// ---- what the server may have got without an answer is not "saved"

/** "base" is changed to `sent`, whose answer does not come; then it is put back. */
async function putBack({ fail = null } = {}) {
  const server = new Server();
  const { queue, seen, storage } = await page(server);
  server.slow = !fail;
  server.fail = fail;
  queue.typed("changed");
  const first = queue.flush();
  await settle();
  queue.typed("base");
  await settle();
  return { server, queue, seen, storage, first };
}

test("a text that was put back while its removal is on its way is not called saved", async () => {
  // Arrange
  // Act
  const { seen } = await putBack();
  // Assert
  assert.equal(seen.states.at(-1), "saving");
});

test("a text that was put back is kept until the server answers", async () => {
  // Arrange
  // Act
  const { storage } = await putBack();
  // Assert
  assert.deepEqual(kept(storage), ["base"]);
});

test("a text that was put back is saved when the answer to its removal was lost", async () => {
  // Arrange
  const { server, queue } = await putBack({ fail: "lost answer" });
  // Act
  await queue.flush();
  // Assert
  assert.equal(server.text(), "base");
});

test("a text that was put back comes again after the page was killed", async () => {
  // Arrange
  const { server, storage } = await putBack();
  server.slow = false;
  await server.letGo(); // its removal arrives, the page is gone
  // Act
  const { opened } = await page(server, storage);
  // Assert
  assert.equal(opened.content, "base");
});

test("a save that was refused leaves nothing unanswered", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  server.fail = "busy";
  queue.typed("one");
  await queue.flush();
  // Act
  queue.typed("one");
  // Assert
  assert.equal(queue.unsaved, false);
});

// ---- an earlier text of the server is no reason to forget a kept one

test("a kept text the server had earlier, but not now, is offered", async () => {
  // Arrange
  const [server, storage, living] = [new Server("first"), new Storage(), new Set()];
  const a = await tab(server, storage, living);
  a.queue.typed("second");
  await a.queue.flush();
  const b = await tab(server, storage, living);
  b.queue.typed("first");
  await settle();
  b.die();
  // Act
  const next = await a.queue.offerNext();
  // Assert
  assert.equal(next, "first");
});

test("a kept text that is older than what this page saved is not asked about", async () => {
  // Arrange
  const [server, storage, living] = [new Server(), new Storage(), new Set()];
  const before = await tab(server, storage, living);
  const { queue } = await tab(server, storage, living);
  before.queue.typed("base word");
  await settle();
  queue.typed("base word"); // the same, by this page
  await queue.flush();
  queue.typed("base word and more");
  await queue.flush();
  before.die();
  // Act
  const next = await queue.offerNext();
  // Assert
  assert.deepEqual([next, kept(storage)], [null, []]);
});

test("a kept text the server has only according to this page is not forgotten", async () => {
  // Arrange
  const [server, storage, living] = [new Server("first"), new Storage(), new Set()];
  const { queue } = await tab(server, storage, living);
  const b = await tab(server, storage, living);
  b.queue.typed("second");
  await b.queue.flush();
  b.queue.typed("first");
  await settle();
  b.die();
  // Act
  await queue.offerNext(); // it has not heard of "second" yet
  // Assert
  assert.deepEqual(kept(storage), ["first"]);
});

// ---- what the line says stays true

test("when the browser is full later, the line above a stopped save says so", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen, storage } = await page(server);
  queue.typed("mine");
  server.write(FILE, "theirs");
  await queue.flush();
  // Act
  storage.full = true;
  queue.typed("mine and more");
  // Assert
  assert.deepEqual(seen.conflicts.map(({ kept: isKept }) => isKept), [true, false]);
});

// ---- half of a converted word is kept, and not sent

test("half a converted word is not sent by a save", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  queue.typed("睡眠");
  queue.converts(true);
  queue.typed("睡眠をそk");
  // Act
  await queue.flush();
  // Assert
  assert.equal(server.text(), "睡眠");
});

test("half a converted word is kept when a save fails", async () => {
  // Arrange
  const server = new Server();
  const { queue, storage } = await page(server);
  queue.typed("睡眠");
  queue.converts(true);
  queue.typed("睡眠をそk");
  server.fail = "lost request";
  // Act
  await queue.flush();
  // Assert
  assert.deepEqual(kept(storage), ["睡眠をそk"]);
});

test("half a converted word is kept when the page is left", async () => {
  // Arrange
  const { queue, storage } = await page(new Server());
  queue.typed("睡眠");
  queue.converts(true);
  queue.typed("睡眠をそk");
  // Act
  queue.keepUnsaved();
  // Assert
  assert.deepEqual(kept(storage), ["睡眠をそk"]);
});

test("a word in Latin letters is kept when the page is left, phones convert those too", async () => {
  // Arrange
  const { queue, storage } = await page(new Server());
  queue.converts(true);
  queue.typed("base word");
  // Act
  queue.keepUnsaved();
  // Assert
  assert.deepEqual(kept(storage), ["base word"]);
});

test("half a converted word is not called saved", async () => {
  // Arrange
  const { queue, seen } = await page(new Server());
  queue.converts(true);
  queue.typed("baseすいm");
  // Act
  await queue.flush();
  // Assert
  assert.equal(seen.states.at(-1), "saving");
});

test("a conversion that never ended holds nothing back in the next section", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  queue.converts(true);
  await queue.open(FILE);
  // Act
  queue.typed("base睡眠");
  await queue.flush();
  // Assert
  assert.equal(server.text(), "base睡眠");
});

test("a phrase nobody converted comes again after the page was killed", async () => {
  // Arrange
  const server = new Server();
  const { queue, storage } = await page(server);
  queue.converts(true);
  queue.typed("baseねむりをはかった");
  await queue.flush();
  // Act
  const { opened } = await page(server, storage);
  // Assert
  assert.equal(opened.content, "baseねむりをはかった");
});

test("an open conversion does not put the old text over a newer one", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  queue.converts(true);
  server.write(FILE, "base睡眠");
  // Act
  await queue.look();
  // Assert
  assert.equal(server.text(), "base睡眠");
});

test("a newer text is shown once the conversion is over", async () => {
  // Arrange
  const server = new Server();
  const { queue, seen } = await page(server);
  queue.converts(true);
  server.write(FILE, "base睡眠");
  await queue.look();
  queue.converts(false);
  // Act
  await queue.look();
  // Assert
  assert.deepEqual(seen.newer, ["base睡眠"]);
});

test("a word converted beside a newer text is asked about, not saved over it", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  queue.converts(true);
  server.write(FILE, "base睡眠");
  await queue.look();
  queue.typed("base測定");
  queue.converts(false);
  // Act
  await queue.flush();
  // Assert
  assert.deepEqual([server.text(), queue.inConflict], ["base睡眠", true]);
});

test("the text chosen in the comparison is saved whole during a conversion", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  queue.typed("mine");
  server.write(FILE, "theirs");
  await queue.flush();
  queue.converts(true);
  // Act
  await queue.saveOn(await queue.theirs(), "mine睡眠");
  // Assert
  assert.equal(server.text(), "mine睡眠");
});

test("theirs is not replaced by the own text when it is taken during a conversion", async () => {
  // Arrange
  const server = new Server();
  const { queue } = await page(server);
  queue.typed("mine");
  server.write(FILE, "base睡眠");
  await queue.flush();
  queue.converts(true);
  await queue.takeTheirs();
  // Act
  await queue.flush();
  // Assert
  assert.equal(server.text(), "base睡眠");
});

test("no kept word is brought into an open conversion", async () => {
  // Arrange
  const [server, storage, living] = [new Server(), new Storage(), new Set()];
  const lost = await tab(server, storage, living);
  const { queue } = await tab(server, storage, living);
  lost.queue.typed("base lost");
  await settle();
  lost.die();
  queue.converts(true);
  // Act
  const next = await queue.offerNext();
  // Assert
  assert.equal(next, null);
});

test("what is typed while an old text is looked up stays in the browser", async () => {
  // Arrange
  const [server, storage, living] = [new Server(), new Storage(), new Set()];
  const { queue } = await tab(server, storage, living);
  const old = { text: "base", version: "v0", sent: [], at: 1, sure: true };
  storage.setItem(`writer-unsaved:${JSON.stringify(["A", "project", FILE])}:old`, JSON.stringify(old));
  server.slow = true;
  const offered = queue.offerNext();
  await settle();
  queue.typed("base word");
  await settle();
  // Act
  await server.letGo();
  await offered;
  // Assert
  assert.deepEqual(kept(storage), ["base word"]);
});

for (const [who, storage, person] of [
  ["a full browser", new Storage(true), "A"],
  ["a page that knows nobody", new Storage(), ""],
]) {
  test(`${who} sends the whole phrase, converted or not`, async () => {
    // Arrange
    const server = new Server();
    const { queue } = await page(server, storage, person);
    queue.converts(true);
    queue.typed("baseねむりをはかった");
    await settle();
    // Act
    await queue.flush();
    // Assert
    assert.equal(server.text(), "baseねむりをはかった");
  });
}

test("a browser that is full at the moment of the save lets the whole phrase be sent", async () => {
  // Arrange
  const server = new Server();
  const { queue, storage } = await page(server);
  queue.typed("base word");
  queue.converts(true);
  storage.full = true;
  queue.typed("base wordをそk");
  // Act
  await queue.flush();
  // Assert
  assert.equal(server.text(), "base wordをそk");
});

test("a page killed after half of its text arrived does not ask about its own text", async () => {
  // Arrange
  const server = new Server();
  const { queue, storage } = await page(server);
  queue.typed("base word");
  queue.converts(true);
  queue.typed("base wordをそk");
  await settle();
  server.slow = true;
  void queue.flush();
  await settle();
  server.slow = false;
  server.write(FILE, "base word"); // it arrived, and the page did not hear of it
  // Act
  const { opened } = await page(server, storage);
  // Assert
  assert.deepEqual({ ...opened }, { content: "base wordをそk", restored: true });
});

// ---- a page nobody looks at takes nothing

/** A page ended with "base lost"; another opens the file while `looked` says who looks. */
async function openedUnseen(looked) {
  const [server, storage, living] = [new Server(), new Storage(), new Set()];
  const lost = await tab(server, storage, living);
  lost.queue.typed("base lost");
  await settle();
  lost.die();
  server.write(FILE, "theirs");
  const drafts = new BrowserDrafts("A", "project", () => storage, [], async () => living);
  const queue = new SaveQueue(
    server,
    drafts,
    { onState() {}, onConflict() {}, onNewerText() {}, isLookedAt: () => looked.now },
    async () => {},
  );
  const asked = () => Array.from(drafts.asked(FILE), ({ text }) => text);
  return { queue, asked, opened: await queue.open(FILE) };
}

test("a page that is opened unseen leaves a kept word for the one that is looked at", async () => {
  // Arrange
  const looked = { now: false };
  // Act
  const { opened } = await openedUnseen(looked);
  // Assert
  assert.deepEqual({ ...opened }, { content: "theirs", restored: false });
});

test("a page that was opened unseen asks about the word once somebody looks", async () => {
  // Arrange
  const looked = { now: false };
  const { queue, asked } = await openedUnseen(looked);
  looked.now = true;
  // Act
  const next = await queue.offerNext();
  // Assert: the file is another one by now
  assert.deepEqual([next, asked()], [null, ["base lost"]]);
});

test("a page that is hidden while the browser is asked takes nothing", async () => {
  // Arrange
  const looked = { now: false };
  const { queue, asked } = await openedUnseen(looked);
  looked.now = true;
  const offered = queue.offerNext();
  await Promise.resolve();
  looked.now = false;
  // Act
  const next = await offered;
  // Assert
  assert.deepEqual([next, asked()], [null, []]);
});

test("only the text that was found is forgotten, not what was typed since", async () => {
  // Arrange
  const storage = new Storage();
  const drafts = new BrowserDrafts("A", "project", () => storage, [], async () => new Set());
  drafts.keep(FILE, { text: "old", sent: [], at: 1 });
  const found = await drafts.latest(FILE);
  drafts.keep(FILE, { text: "new", sent: [], at: 2 });
  // Act
  drafts.forget(found);
  // Assert
  assert.deepEqual(kept(storage), ["new"]);
});

// ---- small ones

test("a word that was typed and removed again does not come back", async () => {
  // Arrange
  const { queue, storage } = await page(new Server());
  queue.typed("base word");
  await settle();
  // Act
  queue.typed("base");
  await settle();
  // Assert
  assert.deepEqual(kept(storage), []);
});

test("a browser that cannot forget a text does not stop the page", async () => {
  // Arrange
  const [server, storage] = [new Server(), new Storage()];
  const { queue } = await page(server, storage);
  queue.typed("base word");
  await settle();
  server.write(FILE, "base word");
  let tries = 0;
  storage.removeItem = () => {
    if (++tries > 50) storage.items.clear(); // else this test never ended
  };
  // Act
  await page(server, storage);
  // Assert
  assert.ok(tries < 5, `${tries} tries`);
});

test("the paper is kept with the text it began from, not once for each save without an answer", async () => {
  // Arrange
  const server = new Server();
  const { queue, storage } = await page(server);
  const paper = "word ".repeat(10000);
  for (const letter of ["a", "b", "c"]) {
    server.fail = "lost request";
    queue.typed(paper + letter);
    await queue.flush();
  }
  // Act
  const letters = [...storage.items.values()].join("").length;
  // Assert
  assert.ok(letters < paper.length * 2.1, `${letters} letters for ${paper.length}`);
});

test("a text an earlier build kept with whole sent texts still counts as its own", async () => {
  // Arrange
  const [server, storage] = [new Server("one"), new Storage()];
  const draft = { text: "one two", version: "v-before", sent: ["one"], at: Date.now(), sure: true };
  const key = `writer-unsaved:${JSON.stringify(["A", "project", FILE])}:old`;
  storage.setItem(key, JSON.stringify(draft));
  // Act
  const { opened } = await page(server, storage);
  // Assert
  assert.deepEqual({ ...opened }, { content: "one two", restored: true });
});

test("a page that opens a file unseen does not write over what it kept of it itself", async () => {
  // Arrange: left while the server did not answer, and opened again as the page is hidden
  const [server, storage, looked] = [new Server(), new Storage(), { now: true }];
  const drafts = new BrowserDrafts("A", "project", () => storage, [], async () => new Set());
  const events = { onState() {}, onConflict() {}, onNewerText() {}, isLookedAt: () => looked.now };
  const queue = new SaveQueue(server, drafts, events, async () => {});
  await queue.open(FILE);
  server.fail = "lost request";
  queue.typed("base word");
  await queue.flush();
  looked.now = false;
  const { content } = await queue.open(FILE);
  // Act
  queue.typed(`${content}!`);
  await settle();
  // Assert
  assert.deepEqual(kept(storage), ["base word!"]);
});

test("a page that is hidden while it opens a file takes nothing of another page", async () => {
  // Arrange
  const [server, storage, living, looked] = [new Server(), new Storage(), new Set(), { now: true }];
  const lost = await tab(server, storage, living);
  lost.queue.typed("base lost");
  await settle();
  lost.die();
  const asked = async () => ((looked.now = false), living); // hidden just while the browser is asked
  const queue = new SaveQueue(
    server,
    new BrowserDrafts("A", "project", () => storage, [], asked),
    { onState() {}, onConflict() {}, onNewerText() {}, isLookedAt: () => looked.now },
    async () => {},
  );
  // Act
  const { content } = await queue.open(FILE);
  // Assert
  assert.equal(content, "base");
});
