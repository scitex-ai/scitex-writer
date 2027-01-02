/**
 * Who is editing the open file, against a small server that keeps holds as the
 * real one does. The clock is a number, so ten minutes pass at once.
 */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

function load(name) {
  const source = fs.readFileSync(path.join(__dirname, "../src", name), "utf8");
  const compiled = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const sandbox = { exports: {}, console: { error() {} }, setTimeout, require: (dependency) => load(`${dependency}.ts`) };
  vm.runInNewContext(compiled, sandbox);
  return sandbox.exports;
}
const { HoldKeeper, IDLE_MS } = load("editing-now.ts");
const { SaveQueue, FileInUseError } = load("save-queue.ts");

const FILE = "a/introduction.tex";
const OTHER = "a/methods.tex";
const SECONDS_90 = 90 * 1000;
const settle = () => new Promise((resolve) => setImmediate(resolve));

/** One hold per file; it ends 90 seconds after the last sign. */
class Server {
  constructor() {
    this.time = 0;
    this.holds = new Map();
    this.signs = [];
    this.knowsHolds = true;
    this.slow = false;
    this.held = [];
  }
  now(name) {
    const hold = this.holds.get(name);
    return hold && hold.until > this.time ? hold : null;
  }
  async sign(name, sign, person) {
    this.signs.push(`${person} ${sign}`);
    if (this.fails) throw this.fails;
    if (!this.knowsHolds) return null;
    const now = this.now(name);
    if (sign === "end" && now?.person === person) this.holds.delete(name);
    if ((sign === "go on" && (!now || now.person === person)) || sign === "take over") {
      const since = now?.person === person ? now.since : this.time;
      this.holds.set(name, { person, since, until: this.time + SECONDS_90 });
    }
    const hold = this.now(name);
    const answer = {
      hold: hold && { ...hold, mine: hold.person === person, name: hold.person },
      version: "v0",
    };
    if (this.slow) await new Promise((resolve) => this.held.push(resolve));
    return answer;
  }
}

async function page(server, person) {
  const seen = { others: [], versions: [], cutOff: [] };
  const keeper = new HoldKeeper(
    { sign: (name, sign) => server.sign(name, sign, person) },
    {
      onOther: (other) => seen.others.push(other?.name ?? null),
      onVersion: (version) => seen.versions.push(version),
      onCutOff: (why) => seen.cutOff.push(why),
    },
    () => server.time,
  );
  await keeper.open(FILE);
  return { keeper, seen };
}

/** A has typed; B has the same file open. */
async function twoPages() {
  const server = new Server();
  const a = await page(server, "A");
  const b = await page(server, "B");
  a.keeper.typed();
  await settle();
  return { server, a: a.keeper, b: b.keeper, seenByB: b.seen };
}

test("opening a file holds nothing", async () => {
  // Arrange
  const server = new Server();
  // Act
  await page(server, "A");
  // Assert
  assert.equal(server.now(FILE), null);
});

test("the first typed character begins the hold", async () => {
  // Arrange
  const server = new Server();
  const { keeper } = await page(server, "A");
  // Act
  keeper.typed();
  await settle();
  // Assert
  assert.equal(server.now(FILE).person, "A");
});

test("quick typing sends one sign", async () => {
  // Arrange
  const server = new Server();
  const { keeper } = await page(server, "A");
  // Act
  for (let count = 0; count < 20; count++) keeper.typed();
  await settle();
  // Assert
  assert.deepEqual(server.signs, ["A look", "A go on"]);
});

test("the other page learns who it is", async () => {
  // Arrange
  const { b } = await twoPages();
  // Act
  await b.tick(true);
  // Assert
  assert.equal(b.other.name, "A");
});

test("typing on a held file does not ask for it", async () => {
  // Arrange
  const { server, b } = await twoPages();
  await b.tick(true);
  server.signs.length = 0;
  // Act
  b.typed();
  await settle();
  // Assert
  assert.deepEqual(server.signs, []);
});

test("a hidden page goes on with its own hold", async () => {
  // Arrange
  const { server, a } = await twoPages();
  server.time = 60 * 1000;
  // Act
  await a.tick(false);
  // Assert
  assert.equal(server.now(FILE).until, server.time + SECONDS_90);
});

test("a hidden page without a hold asks for nothing", async () => {
  // Arrange
  const { server, b } = await twoPages();
  server.signs.length = 0;
  // Act
  await b.tick(false);
  // Assert
  assert.deepEqual(server.signs, []);
});

test("ten minutes without typing free the file", async () => {
  // Arrange
  const { server, a } = await twoPages();
  for (server.time = 0; server.time < IDLE_MS; server.time += 15000) await a.tick(true);
  // Act
  await a.tick(true);
  await settle();
  // Assert
  assert.equal(server.now(FILE), null);
});

test("typing after the pause begins again", async () => {
  // Arrange
  const { server, a } = await twoPages();
  server.time = IDLE_MS;
  await a.tick(true);
  // Act
  a.typed();
  await settle();
  // Assert
  assert.equal(server.now(FILE).person, "A");
});

test("leaving the section frees it", async () => {
  // Arrange
  const { server, a } = await twoPages();
  // Act
  a.leave();
  await settle();
  // Assert
  assert.equal(server.now(FILE), null);
});

test("after a take over the first page knows that it lost the file", async () => {
  // Arrange
  const { a, b } = await twoPages();
  await b.tick(true);
  // Act
  await b.takeOver();
  await a.tick(true);
  // Assert
  assert.deepEqual([a.other.name, a.lost], ["B", true]);
});

test("who never had the file did not lose it", async () => {
  // Arrange
  const { b } = await twoPages();
  // Act
  await b.tick(true);
  // Assert
  assert.equal(b.lost, false);
});

test("the end of the other one is told", async () => {
  // Arrange
  const { server, b, seenByB } = await twoPages();
  await b.tick(true);
  server.time = SECONDS_90;
  // Act
  await b.tick(true);
  // Assert
  assert.deepEqual(seenByB.others.slice(-2), ["A", null]);
});

test("a server without holds is asked once per file", async () => {
  // Arrange
  const server = new Server();
  server.knowsHolds = false;
  const { keeper } = await page(server, "A");
  // Act
  keeper.typed();
  await keeper.tick(true);
  // Assert
  assert.deepEqual(server.signs, ["A look"]);
});

test("an answer for the file before is not taken for this one", async () => {
  // Arrange
  const { server, b } = await twoPages();
  server.slow = true;
  const late = b.tick(true);
  server.slow = false;
  await b.open(OTHER);
  // Act
  server.held[0]();
  await late;
  // Assert
  assert.equal(b.other, null);
});

test("a take over that got no answer is told to the person", async () => {
  // Arrange
  const nobody = { onOther() {}, onVersion() {} };
  const keeper = new HoldKeeper(
    { sign: async (_name, sign) => {
      if (sign === "take over") throw new TypeError("network");
      return { hold: null };
    } },
    nobody,
  );
  await keeper.open(FILE);
  // Act
  const taking = keeper.takeOver();
  // Assert
  await assert.rejects(taking, /network/);
});

/** A save queue whose server refuses while `busy.hold` is set. */
async function queueOnHeldFile() {
  const busy = { hold: { name: "B", mine: false } };
  const stored = { content: "base", version: "v0" };
  const drafts = new Map();
  const seen = { states: [], held: [], conflicts: 0 };
  const queue = new SaveQueue(
    {
      read: async () => ({ ...stored }),
      save: async (_name, content) => {
        if (busy.hold) throw new FileInUseError(busy.hold);
        stored.content = content;
        stored.version = "v1";
        return "v1";
      },
    },
    {
      keep: (name, draft) => Boolean(drafts.set(name, draft)),
      drop: (name) => drafts.delete(name),
      latest: async (name) => drafts.get(name) ?? null,
      others: () => [],
    },
    {
      onState: (state) => seen.states.push(state),
      onHeld: (hold) => seen.held.push(hold.name),
      onConflict: () => seen.conflicts++,
      onNewerText() {},
    },
  );
  await queue.open(FILE);
  queue.typed("mine");
  await queue.flush();
  return { queue, busy, stored, drafts, seen };
}

test("the text of a refused save is kept in the browser", async () => {
  // Arrange
  const { drafts } = await queueOnHeldFile();
  // Act
  const draft = drafts.get(FILE);
  // Assert
  assert.equal(draft.text, "mine");
});

test("a file in use is no changed file", async () => {
  // Arrange
  const { seen } = await queueOnHeldFile();
  // Act
  const { held, conflicts } = seen;
  // Assert
  assert.deepEqual([held, conflicts], [["B"], 0]);
});

test("the kept text is saved when the file is free", async () => {
  // Arrange
  const { queue, busy, stored } = await queueOnHeldFile();
  busy.hold = null;
  // Act
  await queue.look();
  // Assert
  assert.equal(stored.content, "mine");
});

test("a version that is known already asks for nothing", async () => {
  // Arrange
  let reads = 0;
  const queue = new SaveQueue(
    { read: async () => (reads++, { content: "base", version: "v0" }) },
    { keep: () => true, drop() {}, latest: async () => null, others: () => [] },
    { onState() {}, onHeld() {}, onConflict() {}, onNewerText() {} },
  );
  await queue.open(FILE);
  // Act
  await queue.heardOf("v0");
  await settle();
  // Assert
  assert.equal(reads, 1);
});

test("another version is read at once", async () => {
  // Arrange
  const stored = { content: "base", version: "v0" };
  const newer = [];
  const queue = new SaveQueue(
    { read: async () => ({ ...stored }) },
    { keep: () => true, drop() {}, latest: async () => null, others: () => [] },
    { onState() {}, onHeld() {}, onConflict() {}, onNewerText: (text) => newer.push(text) },
  );
  await queue.open(FILE);
  Object.assign(stored, { content: "theirs", version: "v1" });
  // Act
  await queue.heardOf("v1");
  await settle();
  // Assert
  assert.deepEqual(newer, ["theirs"]);
});

const SIGNED_OUT = Object.assign(new Error("401"), { signedOut: true });

/** Bob looks at the file Ada writes in; then every sign of his page fails. */
async function bobWithoutAnswers(fails = new Error("no network")) {
  const server = new Server();
  const ada = await page(server, "ada");
  ada.keeper.typed();
  await settle();
  const bob = await page(server, "bob");
  server.fails = fails;
  return { server, bob };
}

test("one lost sign changes nothing", async () => {
  // Arrange
  const { server, bob } = await bobWithoutAnswers();
  server.time += 15_000;
  // Act
  await bob.keeper.tick(true);
  // Assert
  assert.equal(bob.keeper.cutOff, null);
});

test("without an answer for as long as a hold lasts, nobody is named any more", async () => {
  // Arrange
  const { server, bob } = await bobWithoutAnswers();
  server.time += SECONDS_90;
  // Act
  await bob.keeper.tick(true);
  // Assert
  assert.deepEqual([bob.keeper.cutOff, bob.seen.cutOff], ["no answer", ["no answer"]]);
});

test("the text stays closed while it is not known who is editing", async () => {
  // Arrange
  const { server, bob } = await bobWithoutAnswers();
  server.time += SECONDS_90;
  // Act
  await bob.keeper.tick(true);
  // Assert
  assert.equal(bob.keeper.other.name, "ada");
});

test("an answer ends it", async () => {
  // Arrange
  const { server, bob } = await bobWithoutAnswers();
  server.time += SECONDS_90;
  await bob.keeper.tick(true);
  server.fails = null;
  // Act
  await bob.keeper.tick(true);
  // Assert
  assert.deepEqual([bob.keeper.cutOff, bob.keeper.other], [null, null]);
});

test("a page that is signed out knows it at once", async () => {
  // Arrange
  const { bob } = await bobWithoutAnswers(SIGNED_OUT);
  // Act
  await bob.keeper.tick(true);
  // Assert
  assert.equal(bob.keeper.cutOff, "signed out");
});

test("a page knows that somebody else is signed in now", async () => {
  // Arrange
  const refusal = Object.assign(new Error("401"), { signedOut: true, body: { code: "somebody_else" } });
  const { bob } = await bobWithoutAnswers(refusal);
  // Act
  await bob.keeper.tick(true);
  // Assert
  assert.equal(bob.keeper.cutOff, "somebody else");
});

test("a page where nobody else writes says nothing of a lost network", async () => {
  // Arrange
  const server = new Server();
  const bob = await page(server, "bob");
  server.fails = new Error("no network");
  server.time += SECONDS_90;
  // Act
  await bob.keeper.tick(true);
  // Assert
  assert.equal(bob.keeper.cutOff, null);
});
