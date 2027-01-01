/**
 * Text that was kept for another file than the open one: the person is told, and
 * the clock alone takes nothing away.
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
const { BrowserDrafts, removeOldDrafts } = load("draft-store.ts");
const { KeptElsewhere } = load("kept-elsewhere.ts");

const DAY = 24 * 60 * 60 * 1000;

class Storage {
  constructor() {
    this.items = new Map();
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
    this.items.set(key, value);
  }
  removeItem(key) {
    this.items.delete(key);
  }
}

/** A browser in which `person` left the text "mine" in "methods.tex". */
function left({ person = "A", files = { "methods.tex": "theirs" }, living = new Set() } = {}) {
  const storage = new Storage();
  const drafts = (who) => new BrowserDrafts(who, "project", () => storage, [], async () => living);
  const before = drafts(person);
  before.keep("methods.tex", { text: "mine", sent: [], at: 1 });
  const server = {
    read: async (path) => (path in files ? { content: files[path], version: "v1" } : null),
  };
  const kept = new KeptElsewhere(drafts("A"), server);
  return { storage, before, kept, living, server };
}

const clean = (storage, now, living = new Set()) =>
  removeOldDrafts(() => storage, () => now, async () => living);

test("a kept text of another section is named", async () => {
  // Arrange
  const { kept } = left();
  // Act
  const { path, text, gone } = await kept.next("introduction.tex");
  // Assert
  assert.deepEqual([path, text, gone], ["methods.tex", "mine", false]);
});

test("a kept text whose file is gone or has another name now is named as such", async () => {
  // Arrange
  const { kept } = left({ files: {} });
  // Act
  const { gone } = await kept.next("introduction.tex");
  // Assert
  assert.equal(gone, true);
});

test("each is named once, not at every look", async () => {
  // Arrange
  const { kept } = left();
  kept.seen(await kept.next("introduction.tex"));
  // Act
  const again = await kept.next("introduction.tex");
  // Assert
  assert.equal(again, null);
});

test("the text of the open section is not named here", async () => {
  // Arrange
  const { kept } = left();
  // Act
  const found = await kept.next("methods.tex");
  // Assert
  assert.equal(found, null);
});

test("what an open page keeps is its own matter", async () => {
  // Arrange
  const { kept, living, before } = left();
  living.add(before.page);
  // Act
  const found = await kept.next("introduction.tex");
  // Assert
  assert.equal(found, null);
});

test("another person's text is not named", async () => {
  // Arrange
  const { kept } = left({ person: "B" });
  // Act
  const found = await kept.next("introduction.tex");
  // Assert
  assert.equal(found, null);
});

test("a text the server has by now is forgotten, not named", async () => {
  // Arrange
  const { kept, storage } = left({ files: { "methods.tex": "mine" } });
  // Act
  const found = await kept.next("introduction.tex");
  // Assert
  assert.deepEqual([found, storage.length], [null, 0]);
});

test("when the server does not answer the text is named another time", async () => {
  // Arrange
  const { kept, server } = left();
  const { read } = server;
  server.read = async () => {
    throw new TypeError("network");
  };
  await kept.next("introduction.tex");
  server.read = read;
  // Act
  const found = await kept.next("introduction.tex");
  // Assert
  assert.equal(found?.path, "methods.tex");
});

test("a text whose line nobody saw is named again", async () => {
  // Arrange
  const { kept } = left();
  await kept.next("introduction.tex");
  // Act
  const again = await kept.next("introduction.tex");
  // Assert
  assert.equal(again?.path, "methods.tex");
});

test("a text whose line nobody saw does not go by the clock", async () => {
  // Arrange
  const { storage, kept } = left();
  await kept.next("introduction.tex");
  // Act
  await clean(storage, Date.now() + 100 * DAY);
  // Assert
  assert.equal(storage.length, 1);
});

test("a file that cannot be read hides no other text", async () => {
  // Arrange
  const { kept, before, server } = left({ files: { "methods.tex": "theirs", "broken.tex": "" } });
  before.keep("broken.tex", { text: "newer", sent: [], at: 2 });
  const { read } = server;
  server.read = async (path) => {
    if (path === "broken.tex") throw Object.assign(new Error("400"), { status: 400 });
    return read(path);
  };
  // Act
  const found = await kept.next("introduction.tex");
  // Assert
  assert.equal(found?.path, "methods.tex");
});

test("a text nobody was told about does not go by the clock", async () => {
  // Arrange
  const { storage } = left();
  // Act
  await clean(storage, 100 * DAY);
  // Assert
  assert.equal(storage.length, 1);
});

test("a text the person was told about goes seven days later", async () => {
  // Arrange
  const { storage, kept } = left();
  kept.seen(await kept.next("introduction.tex"));
  // Act
  await clean(storage, Date.now() + 7.1 * DAY);
  // Assert
  assert.equal(storage.length, 0);
});

test("a text the person was told about stays for seven days", async () => {
  // Arrange
  const { storage, kept } = left();
  kept.seen(await kept.next("introduction.tex"));
  // Act
  await clean(storage, Date.now() + 6.9 * DAY);
  // Assert
  assert.equal(storage.length, 1);
});

test("the clock takes nothing from a page that is open", async () => {
  // Arrange
  const { storage, kept, before } = left();
  kept.seen(await kept.next("introduction.tex"));
  // Act
  await clean(storage, Date.now() + 100 * DAY, new Set([before.page]));
  // Assert
  assert.equal(storage.length, 1);
});

/** Two texts of an earlier build, which did not say whose they are, and a broken one. */
function nobodys() {
  const { storage, kept } = left();
  const text = JSON.stringify({ text: "x", sent: [], at: 1 });
  storage.setItem('writer-unsaved:["project","a.tex"]:x', text);
  storage.setItem('writer-unsaved:["","project","b.tex"]:y', text);
  storage.setItem('writer-unsaved:["A","project","c.tex"]:z', "{");
  return { storage, kept };
}

test("texts that can be shown to nobody are counted", () => {
  // Arrange
  const { kept } = nobodys();
  // Act
  const count = kept.nobodys();
  // Assert
  assert.equal(count, 3);
});

test("their number is told once", () => {
  // Arrange
  const { kept } = nobodys();
  kept.nobodys();
  // Act
  const again = kept.nobodys();
  // Assert
  assert.equal(again, 0);
});

test("texts that can be shown to nobody are not deleted", async () => {
  // Arrange
  const { storage } = nobodys();
  // Act
  await clean(storage, 100 * DAY);
  // Assert
  assert.equal(storage.length, 4);
});
