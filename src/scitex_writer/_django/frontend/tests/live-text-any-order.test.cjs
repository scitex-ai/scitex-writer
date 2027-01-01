/**
 * "Saved" is never said too early and "saving" always ends, whatever the line does.
 *
 * The real page side of a shared text, a clock of its own, and a small room that
 * answers in the order of _together/_room.py. Messages take between nothing and
 * four seconds, lines break with messages on their way, and somebody else deletes
 * the same letters. The server cuts long messages; here some short ones are cut too. Each number is one course of events; it can be played again.
 */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");
const Y = require("yjs");
const sync = require("y-protocols/sync");
const encoding = require("lib0/encoding");
const decoding = require("lib0/decoding");

const SRC = path.join(__dirname, "../src");
const COURSES = 150;
const [SYNC, ROOM, RIGHTS, SAVED, PART] = [0, 100, 101, 102, 103];
const compile = (name) =>
  ts.transpileModule(fs.readFileSync(path.join(SRC, name), "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, esModuleInterop: true },
  }).outputText;
const [LIVE, KEPT, RECOVERY, PRESENCE, WIRE] = ["live-text.ts", "kept-letters.ts", "kept-recovery.ts", "live-shared/presence.ts", "live-shared/wire.ts"].map(compile);

function chance(seed) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Everything that happens later, in its order; `after` is called behind each thing. */
function ownClock() {
  const things = new Map();
  let [now, count] = [1_000_000, 0];
  const at = (when, what) => (things.set(++count, { when, what }), count);
  return {
    now: () => now,
    at,
    later: (what, ms = 0) => at(now + ms, what),
    not: (number) => things.delete(number),
    every(what, ms) {
      const id = ++count;
      const again = () => {
        what();
        things.set(id, { when: now + ms, what: again });
      };
      things.set(id, { when: now + ms, what: again });
      return id;
    },
    until(end, after) {
      for (;;) {
        let next = null;
        for (const [id, { when }] of things)
          if (when <= end && (!next || when < next.when || (when === next.when && id < next.id))) next = { id, when };
        if (!next) break;
        const { what } = things.get(next.id);
        things.delete(next.id);
        now = Math.max(now, next.when);
        what();
        after();
      }
      now = end;
    },
  };
}

/** The room of the server and its file. */
function aRoom(clock, random) {
  const doc = new Y.Doc();
  doc.getText("text").insert(0, "In the file before.");
  const room = { doc, lines: new Set(), onDisk: doc.getText("text").toString(), file: Y.encodeStateAsUpdate(doc), version: 1 };
  let [waits, busy] = [0, false];
  const text = () => doc.getText("text").toString();
  const message = (kind, fill) => {
    const e = encoding.createEncoder();
    encoding.writeVarUint(e, kind);
    fill(e);
    return encoding.toUint8Array(e);
  };
  let has = Y.encodeStateVector(doc);
  const said = () => {
    const what = { saved: true, version: String(room.version), has: Buffer.from(has).toString("hex"), open: text() !== room.onDisk, copy: "" };
    return new Uint8Array([SAVED, ...Buffer.from(JSON.stringify(what))]);
  };
  const save = () => {
    if (busy) return void (waits = clock.later(save, 100));
    busy = true;
    const now = { text: text(), state: Y.encodeStateAsUpdate(doc), has: Y.encodeStateVector(doc) };
    clock.later(() => {
      [busy, room.onDisk, room.file, has] = [false, now.text, now.state, now.has];
      room.version++;
      room.lines.forEach((line) => line.tell(said()));
    }, random() * 300);
  };
  doc.on("update", (update) => {
    const news = message(SYNC, (e) => sync.writeUpdate(e, update));
    room.lines.forEach((line) => line.tell(news));
    clock.not(waits);
    waits = clock.later(save, 500);
  });
  room.hear = (line, bytes) => {
    if (bytes[0] === ROOM) {
      room.lines.add(line);
      line.tell(message(SYNC, (e) => sync.writeSyncStep1(e, doc)));
      return line.tell(said());
    }
    if (!room.lines.has(line) || bytes[0] !== SYNC) return;
    const answer = encoding.createEncoder();
    encoding.writeVarUint(answer, SYNC);
    sync.readSyncMessage(decoding.createDecoder(bytes.slice(1)), answer, doc, line);
    if (encoding.length(answer) > 1) line.tell(encoding.toUint8Array(answer));
  };
  return room;
}

/** Lines that keep the order, and break. */
function socketsTo(room, clock, random, lines) {
  return class Line {
    static CONNECTING = 0;
    static OPEN = 1;
    static CLOSED = 3;
    readyState = 0;
    bufferedAmount = 0;
    slow = random() < 0.5 ? 4000 : 50;
    there = 0;
    back = 0;
    constructor() {
      lines.push(this);
      clock.later(() => {
        if (this.readyState) return;
        this.readyState = 1;
        this.onopen?.();
        this.tell(new Uint8Array([RIGHTS, ...Buffer.from('{"write":true}')]));
        this.tell(new Uint8Array([ROOM, 7, 7, 7]));
      }, random() * this.slow);
    }
    send(bytes) {
      if (this.readyState !== 1) return;
      const sent = Uint8Array.from(bytes);
      this.there = Math.max(this.there, clock.now() + random() * this.slow);
      clock.at(this.there, () => this.broken || room.hear(this, sent));
    }
    tell(bytes) {
      const cut = 1 + Math.floor(random() * bytes.length);
      if (random() < 0.7 || cut >= bytes.length) return this.brings(bytes);
      this.brings(new Uint8Array([PART, 11, ...bytes.slice(0, cut)]));
      this.brings(new Uint8Array([PART, 10, ...bytes.slice(cut)]));
    }
    brings(bytes) {
      this.back = Math.max(this.back, clock.now() + random() * this.slow);
      clock.at(this.back, () => this.readyState === 1 && this.onmessage?.({ data: Uint8Array.from(bytes).buffer }));
    }
    close() {
      this.breaks(1000);
    }
    breaks(code = 1006) {
      if (this.readyState === 3) return;
      [this.readyState, this.broken] = [3, true];
      room.lines.delete(this);
      this.onclose?.({ code });
    }
  };
}

function aPage(room, clock, random) {
  const lines = [];
  class Clock extends Date {
    static now = clock.now;
  }
  const nothing = () => {};
  class Binding {
    destroy() {}
    _rerenderDecorations() {}
  }
  const quiet = { addEventListener: nothing, removeEventListener: nothing };
  const sandbox = {
    Date: Clock, Map, Set, Uint8Array, ArrayBuffer, TextDecoder, TextEncoder, JSON, btoa, atob, console,
    WebSocket: socketsTo(room, clock, random, lines),
    document: { ...quiet, visibilityState: "visible" },
    window: { ...quiet, setTimeout: clock.later, clearTimeout: clock.not, setInterval: clock.every, clearInterval: clock.not },
    setTimeout: clock.later,
    clearTimeout: clock.not,
  };
  vm.createContext(sandbox);
  vm.runInContext("Math", sandbox).random = random;
  const load = (code, others) => {
    const exports = {};
    vm.runInContext(`(function (exports, require) {${code}\n})`, sandbox)(exports, (name) => others[name] ?? require(name));
    return exports;
  };
  const kept = load(KEPT, {});
  const recovery = load(RECOVERY, {});
  const { LiveText } = load(LIVE, {
    "./kept-letters": kept, "./kept-recovery": recovery,
    "./live-shared/presence": load(PRESENCE, {}), "./live-shared/wire": load(WIRE, {}),
    "y-monaco": { MonacoBinding: Binding },
  });
  const states = [];
  const heard = { onState: (state) => states.push(state), onWriters: nothing, onRight: nothing, onCopy: nothing, onEnd: () => states.push("ended") };
  const live = new LiveText("ws://here", heard);
  live.bind({ getModel: () => ({ setEOL: nothing }), onKeyDown: () => ({ dispose: nothing }) });
  return { live, recovery, states, lines, doc: live.doc, text: live.text };
}

/** The number of the letter at `index`. */
function numberAt(text, index) {
  for (let item = text._start; item; item = item.right) {
    if (item.deleted || !item.countable) continue;
    if (index < item.length) return Y.createID(item.id.client, item.id.clock + index);
    index -= item.length;
  }
  throw new Error("no letter there");
}

/** One course of events: what went wrong, or an empty text. */
function play(seed) {
  const random = chance(seed);
  const clock = ownClock();
  const room = aRoom(clock, random);
  const page = aPage(room, clock, random);
  const removed = [];
  let [letter, wrong] = [0x4e00, ""];
  const inFile = () => {
    const file = new Y.Doc();
    Y.applyUpdate(file, room.file);
    const typed = Y.getState(file.store, page.doc.clientID) >= Y.getState(page.doc.store, page.doc.clientID);
    return typed && removed.every((id) => Y.getState(file.store, id.client) > id.clock && Y.getItem(file.store, id).deleted);
  };
  const look = () => {
    if (wrong || !page.doc.getText("text").length) return;
    if ((page.states.at(-1) === "saved" || !page.live.unsaved) && !inFile()) wrong = `course ${seed}: saved said too early`;
  };
  const inText = (text, change) => text.doc.transact(change, "somebody");
  const does = [
    () => inText(page.text, () => page.text.insert(Math.floor(random() * (page.text.length + 1)), String.fromCharCode(letter++))),
    () => {
      const index = Math.floor(random() * page.text.length);
      removed.push(numberAt(page.text, index));
      inText(page.text, () => page.text.delete(index, 1));
    },
    () => {
      const theirs = room.doc.getText("text"); // the letter removed last goes there too, at the same time
      const index = Math.floor(random() * theirs.length);
      if (theirs.length > 5) inText(theirs, () => theirs.delete(index, 1));
    },
    () => page.lines.at(-1).breaks(),
  ];
  clock.until(clock.now() + 9000, look);
  for (let n = 0; n < 25 && !wrong; n++) {
    const which = random();
    const now = which < 0.3 ? 0 : which < 0.75 ? 1 : which < 0.88 ? 2 : 3;
    if (now !== 1 || page.text.length > 5) does[now]();
    look();
    clock.until(clock.now() + random() ** 3 * 4000, look);
  }
  clock.until(clock.now() + 120_000, look);
  if (!wrong && page.states.at(-1) !== "saved") wrong = `course ${seed}: ends with ${page.states.at(-1)}`;
  if (!wrong && page.live.content !== room.onDisk) wrong = `course ${seed}: the file has another text`;
  page.live.stop();
  return wrong;
}

test(`"saved" is said in time, neither too early nor never, in ${COURSES} courses of events`, () => {
  // Arrange
  const seeds = Array.from({ length: COURSES }, (_, n) => n + 1);
  // Act
  const wrong = seeds.map(play).filter(Boolean);
  // Assert
  assert.deepEqual(wrong, []);
});

/** Ada wrote inside Bob's words; the room has been set back and knows neither. */
function setBack(twoTabs = false) {
  const random = chance(1);
  const clock = ownClock();
  const room = aRoom(clock, random);
  const bob = new Y.Doc();
  Y.applyUpdate(bob, Y.encodeStateAsUpdate(room.doc));
  const before = Y.encodeStateVector(bob);
  bob.getText("text").insert(3, "Bobs words. ");
  const ada = new Y.Doc();
  Y.applyUpdate(ada, Y.encodeStateAsUpdate(bob));
  const without = Y.encodeStateVector(ada);
  ada.getText("text").insert(7, " ADAS SENTENCE");
  const kept = { room: "64070707", state: Buffer.from(Y.encodeStateAsUpdate(ada, without)).toString("base64") };
  const page = aPage(room, clock, random);
  const second = twoTabs ? aPage(room, clock, random) : undefined;
  clock.until(clock.now() + 20_000, () => {});
  const storage = new Map([["draft", kept]]);
  const offer = (tab, draft, stored = () => storage.get("draft") === draft) => {
    tab.recovery.offerRecovery?.(draft, stored);
    return tab.live.takeUp(draft);
  };
  const taken = offer(page, kept);
  if (second) offer(second, kept);
  const pass = (ms) => clock.until(clock.now() + ms, () => {});
  const bobComes = () => Y.applyUpdate(room.doc, Y.encodeStateAsUpdate(bob, before), "bob");
  return { room, page, second, kept, storage, taken, offer, pass, bobComes };
}

test("kept words that find their place later reach the paper", () => {
  const { room, page, pass, bobComes } = setBack();
  bobComes();
  pass(30_000);
  const seen = [page.live.content.includes("ADAS SENTENCE"), room.onDisk.includes("ADAS SENTENCE"), page.states.at(-1)];
  page.live.stop();
  assert.deepEqual(seen, [true, true, "saved"]);
});

test("discarded recovery does not enter when its dependencies arrive", () => {
  // Arrange
  const { room, page, kept, pass, bobComes } = setBack();
  // Act
  page.recovery.cancelKeptRecovery(kept);
  bobComes();
  pass(30_000);
  const seen = [page.live.content.includes("ADAS SENTENCE"), room.onDisk.includes("ADAS SENTENCE")];
  page.live.stop();
  // Assert
  assert.deepEqual(seen, [false, false]);
});

test("words accepted as fresh text do not arrive a second time", () => {
  // Arrange
  const { room, page, kept, pass, bobComes } = setBack();
  // Act
  page.recovery.cancelKeptRecovery(kept);
  page.text.insert(0, " ADAS SENTENCE ");
  bobComes();
  pass(30_000);
  const copies = room.onDisk.split("ADAS SENTENCE").length - 1;
  page.live.stop();
  // Assert
  assert.equal(copies, 1);
});

for (const choice of ["discard", "fresh"]) {
  test(`another tab cannot publish the queued draft after ${choice}`, () => {
    // Arrange
    const { room, page, second, kept, storage, pass, bobComes } = setBack(true);
    // Act
    storage.delete("draft");
    page.recovery.cancelKeptRecovery(kept);
    if (choice === "fresh") page.text.insert(0, " ADAS SENTENCE ");
    bobComes();
    pass(30_000);
    const copies = room.onDisk.split("ADAS SENTENCE").length - 1;
    second.live.stop();
    page.live.stop();
    // Assert
    assert.equal(copies, Number(choice === "fresh"));
  });
}

test("kept words without a place are asked about, and the page does not say that it saves for ever", () => {
  const { page, taken, pass } = setBack();
  pass(60_000);
  const seen = [taken, page.live.content.includes("ADAS SENTENCE"), page.live.unsaved];
  page.live.stop();
  assert.deepEqual(seen, [false, false, false]);
});

test("letters of somebody else that wait for theirs do not make the own ones doubtful", () => {
  const { room, page, offer, pass } = setBack();
  const mine = new Y.Doc();
  Y.applyUpdate(mine, Y.encodeStateAsUpdate(room.doc));
  const before = Y.encodeStateVector(mine);
  mine.getText("text").insert(0, "Mine. ");
  const taken = offer(page, { room: "64070707", state: Buffer.from(Y.encodeStateAsUpdate(mine, before)).toString("base64") }, () => true);
  pass(1);
  page.live.stop();
  assert.equal(taken, true);
});

test("of kept words that wait for two others, those that find their place reach the paper", () => {
  const { room, page, offer, pass, bobComes } = setBack();
  // Eve's words are nowhere: what stands inside them has no place.
  const eve = new Y.Doc();
  Y.applyUpdate(eve, Y.encodeStateAsUpdate(room.doc));
  const start = Y.encodeStateVector(eve);
  const cara = new Y.Doc();
  Y.applyUpdate(cara, Y.encodeStateAsUpdate(eve));
  cara.getText("text").insert(3, "Caras words. ");
  const both = new Y.Doc();
  Y.applyUpdate(both, Y.encodeStateAsUpdate(cara));
  eve.getText("text").insert(3, "Eves words. ");
  Y.applyUpdate(both, Y.encodeStateAsUpdate(eve));
  const without = Y.encodeStateVector(both);
  const inside = (words, mine) => both.getText("text").insert(both.getText("text").toString().indexOf(words) + 4, mine);
  inside("Caras words", "ONE");
  inside("Eves words", "TWO");
  offer(page, { room: "64070707", state: Buffer.from(Y.encodeStateAsUpdate(both, without)).toString("base64") }, () => true);
  bobComes();
  Y.applyUpdate(room.doc, Y.encodeStateAsUpdate(cara, start), "cara");
  pass(30_000);
  const seen = ["ONE", "TWO"].map((mine) => [page.live.content.includes(mine), room.onDisk.includes(mine)]);
  page.live.stop();
  assert.deepEqual(seen, [[true, true], [false, false]]);
});
