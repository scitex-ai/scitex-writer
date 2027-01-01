/**
 * The question about words of the last visit: what the person deleted is told,
 * too, whatever they do in the comparison.
 */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

/** As much of an element as the line above the text needs. */
class Element {
  constructor() {
    this.children = [];
    this.hidden = false;
    this.listeners = {};
    this.classList = { add() {}, remove() {}, toggle() {} };
    this.dataset = {};
  }
  append(...children) {
    this.children.push(...children);
  }
  replaceChildren(...children) {
    this.children = children;
  }
  before() {}
  remove() {}
  focus() {}
  setAttribute() {}
  addEventListener(name, listener) {
    this.listeners[name] = listener;
  }
  querySelectorAll() {
    return this.children;
  }
}

const context = vm.createContext({
  console: { error() {} },
  setTimeout: () => 0, // the page looks once; every further look is the test's own
  document: { createElement: () => new Element(), documentElement: { lang: "en" } },
});
const loaded = new Map();
function load(name) {
  if (!loaded.has(name)) {
    const source = fs.readFileSync(path.join(__dirname, "../src", `${name}.ts`), "utf8");
    const { outputText } = ts.transpileModule(source, {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
    });
    const module = { exports: {} };
    const inner = (other) => load(other.replace("./", ""));
    vm.runInContext(`(function (exports, require) {${outputText}\n})`, context)(module.exports, inner);
    loaded.set(name, module.exports);
  }
  return loaded.get(name);
}
const { KeptWords } = load("kept-words");
const { BrowserDrafts } = load("draft-store");
const { withMissing } = load("missing-words");
const { recoverySource, watchRecoveryChoices } = load("kept-recovery");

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

const NOW = "One. Two. Three.";
/** "Two." was deleted and "Four." written; what it began from is not known. */
const KEPT = "One. Three. Four.";

async function saveAmbiguousDraft(suffix, arriveWith, undoAndGoBack = false) {
  const storage = new Storage();
  const drafts = new BrowserDrafts("A", "project", () => storage);
  const base = "Alpha\n\nBeta\nEnd.\n";
  const kept = `Alpha\nBeta\nEnd${suffix}.\n`;
  const ambiguous = "Alpha\n\nnote\n\nBeta\nEnd.\n";
  let screen = arriveWith === "ambiguity" ? base : ambiguous;
  let comparison = "";
  drafts.putBeside("a.tex", kept, base);
  const page = {
    now: () => screen,
    stored: () => screen,
    free: () => true,
    onAsk() {},
    async compare(_now, mine, _at, onTyped) {
      comparison = mine;
      if (undoAndGoBack) {
        onTyped(`${mine} typed`);
        onTyped(mine);
        return { mine, choice: "back" };
      }
      return { mine, choice: "save" };
    },
    async arrived() {
      if (arriveWith === "comparison") screen = comparison;
      if (arriveWith === "ambiguity") screen = ambiguous;
      return true;
    },
    put: async () => true,
  };
  const words = new KeptWords("a.tex", drafts, page, new Element(), 0);
  await words.compare(drafts.asked("a.tex")[0]);
  return { left: Array.from(drafts.asked("a.tex"), ({ text }) => text), kept };
}

test("saving unchanged comparison text leaves an ambiguous draft in the browser", async () => {
  // Arrange
  // Act
  const { left, kept } = await saveAmbiguousDraft("");

  // Assert
  assert.deepEqual(left, [kept]);
});

test("a concurrent arrival of the proposed text leaves its unresolved draft in the browser", async () => {
  // Arrange
  // Act
  const { left, kept } = await saveAmbiguousDraft(" kept", "comparison");

  // Assert
  assert.deepEqual(left, [kept]);
});

test("saving some edits preserves the draft when a concurrent edit makes the rest ambiguous", async () => {
  // Arrange
  // Act
  const { left, kept } = await saveAmbiguousDraft(" kept", "ambiguity");

  // Assert
  assert.deepEqual(left, [kept]);
});

test("undoing all comparison edits and going back leaves only the original draft", async () => {
  // Arrange
  // Act
  const { left, kept } = await saveAmbiguousDraft("", undefined, true);

  // Assert
  assert.deepEqual(left, [kept]);
});

/** The person types in the comparison and ends it with `choice`. Which kept texts still lack words of now? */
async function afterTyping(choice, began) {
  const storage = new Storage();
  const drafts = new BrowserDrafts("A", "project", () => storage);
  const place = JSON.stringify(["A", "project", "a.tex\n(asked)"]);
  const key = `writer-unsaved:${place}:old`;
  storage.setItem(key, JSON.stringify({ text: KEPT, sent: [], at: 1, began, room: "paper", state: "pending" }));
  let screen = NOW;
  const page = {
    now: () => screen,
    stored: () => screen,
    look: async () => {},
    free: () => true,
    decide: (action) => action(),
    async compare(now, mine, at, onTyped) {
      onTyped(`${mine} Five.`);
      return { mine: `${mine} Five.`, choice };
    },
    arrived: async () => true,
    comes: () => false,
    async put(text) {
      screen = text;
      return true;
    },
    copy: async () => {},
    copyTheirs: async () => {},
    failed: () => false,
    onAsk() {},
  };
  const cancelled = [];
  const stopWatching = watchRecoveryChoices(({ state }) => cancelled.push(state));
  try {
    const words = new KeptWords("a.tex", drafts, page, new Element(), 0);
    await words.compare(drafts.asked("a.tex")[0]);
  } finally {
    stopWatching();
  }
  const left = [...storage.items.values()].map((item) => JSON.parse(item));
  return { screen, left, cancelled, told: left.filter((one) => withMissing(screen, one.text, one.began).shorter) };
}

for (const choice of ["save", "back", "both"]) {
  test(`a deletion is still told after typing in the comparison and "${choice}"`, async () => {
    // Arrange
    // Act
    const { told } = await afterTyping(choice);
    // Assert
    assert.deepEqual(told.map(({ text }) => text), [KEPT]);
  });
}

test("what was typed in the comparison is kept when the person goes back", async () => {
  // Arrange
  // Act
  const { left } = await afterTyping("back");
  // Assert
  assert.equal(left.filter(({ text }) => text.endsWith("Five.")).length, 1);
});

test("typing in the comparison withdraws the original attempt even on back", async () => {
  // Arrange
  // Act
  const { cancelled } = await afterTyping("back", NOW);
  // Assert
  assert.deepEqual(cancelled, ["pending"]);
});

test("a choice retires the shared update while preserving the draft text", () => {
  // Arrange
  const storage = new Storage();
  const first = new BrowserDrafts("A", "project", () => storage);
  const second = new BrowserDrafts("A", "project", () => storage);
  const key = `writer-unsaved:${JSON.stringify(["A", "project", "a.tex\n(asked)"])}:old`;
  const draft = { text: KEPT, sent: [], at: 1, room: "paper", state: "pending" };
  storage.setItem(key, JSON.stringify(draft));
  const anotherTab = second.asked("a.tex")[0];
  const stillStored = recoverySource(anotherTab);

  // Act
  const withdrawn = first.withdrawRecovery({ ...draft, key });
  const kept = second.asked("a.tex")[0];

  // Assert
  assert.deepEqual([withdrawn, stillStored(), kept.text, kept.state], [true, false, KEPT, undefined]);
});

test("a copy whose beginning is known leaves nothing after it was saved", async () => {
  // Arrange
  // Act
  const { left } = await afterTyping("save", "One. Two. Three.");
  // Assert
  assert.deepEqual(left, []);
});
