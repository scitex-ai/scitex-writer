/**
 * A page for the tests: its own modules, an editor of plain strings, a browser's
 * store and a server that answers when it is told.
 */
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const FILE = "01_manuscript/contents/introduction.tex";
const TEXT = "\\section{Introduction}\nWe measured sleep.";
const settle = async () => {
  for (let turn = 0; turn < 5; turn++) await new Promise((resolve) => setImmediate(resolve));
};

class Element {
  constructor() {
    this.children = [];
    this.dataset = {};
    this.style = {};
    this.hidden = false;
    this.classList = { add() {}, remove() {}, toggle() {}, contains: () => false };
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
  removeAttribute() {}
  addEventListener() {}
  querySelector() {
    return null;
  }
  querySelectorAll() {
    return [];
  }
}

class Storage {
  constructor() {
    this.items = new Map();
    this.full = false;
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

/** Like Monaco: a new value puts the cursor to the top, and a locked editor takes no key. */
class Editor {
  constructor(text) {
    this.text = text;
    this.from = this.to = text.length;
    this.readOnly = false;
    this.on = {};
  }
  getEditor() {
    return this;
  }
  getModel() {
    return this;
  }
  getValue() {
    return this.text;
  }
  setValue(text) {
    this.text = text;
    this.from = this.to = 0;
    this.on.content?.();
  }
  setReadOnly(yes) {
    this.readOnly = yes;
  }
  onDidChangeModelContent(listener) {
    this.on.content = listener;
  }
  onDidCompositionStart(listener) {
    this.on.start = listener;
  }
  onDidCompositionEnd(listener) {
    this.on.end = listener;
  }
  getPositionAt(at) {
    const lines = this.text.slice(0, at).split("\n");
    return { lineNumber: lines.length, column: lines.at(-1).length + 1 };
  }
  getOffsetAt({ lineNumber, column }) {
    const lines = this.text.split("\n").slice(0, lineNumber);
    const last = lines.pop() ?? "";
    return lines.join("\n").length + (lines.length ? 1 : 0) + Math.min(column - 1, last.length);
  }
  getSelections() {
    const [start, end] = [this.getPositionAt(this.from), this.getPositionAt(this.to)];
    return [
      {
        selectionStartLineNumber: start.lineNumber,
        selectionStartColumn: start.column,
        positionLineNumber: end.lineNumber,
        positionColumn: end.column,
      },
    ];
  }
  setSelections([one]) {
    const { selectionStartLineNumber, selectionStartColumn, positionLineNumber, positionColumn } = one;
    this.from = this.getOffsetAt({ lineNumber: selectionStartLineNumber, column: selectionStartColumn });
    this.to = this.getOffsetAt({ lineNumber: positionLineNumber, column: positionColumn });
  }
  saveViewState() {
    return this.getSelections();
  }
  restoreViewState(place) {
    this.setSelections(place);
  }
  /** A key. False when the editor did not take it. */
  type(letters) {
    if (this.readOnly) return false;
    const [from, to] = [Math.min(this.from, this.to), Math.max(this.from, this.to)];
    this.text = this.text.slice(0, from) + letters + this.text.slice(to);
    this.from = this.to = from + letters.length;
    this.on.content?.();
    return true;
  }
}

/**
 * A page with a shared text on its screen. The file is read when `waiting` is let go.
 * `living`: the pages of this browser that are open.
 */
function sharedPage({ onServer = TEXT, screen = TEXT, person = "A", storage = new Storage(), living = new Set() } = {}) {
  const [editor, saves, waiting, timers] = [new Editor(screen), [], [], []];
  const answer = (status, body) => ({ ok: status < 400, status, statusText: "", headers: new Map(), json: async () => body, text: async () => JSON.stringify(body) });
  const file = { content: onServer, version: "v1" };
  const fetch = async (url, options = {}) => {
    const body = options.body ? JSON.parse(options.body) : {};
    if (!String(url).includes("api/file")) return answer(404, { error: "none" });
    if (body.hold) return answer(200, { hold: null });
    if (body.content !== undefined) {
      saves.push(body.content);
      Object.assign(file, { content: body.content, version: `v${saves.length + 1}` });
      return answer(200, { success: true, version: file.version });
    }
    const status = await new Promise((resolve) => waiting.push(resolve));
    return answer(status, status < 400 ? { ...file } : { error: "no" });
  };
  const held = () => [...living].map((page) => ({ name: `writer-page:${page}` }));
  const locks = { request: async () => {}, query: async () => ({ held: held() }) };
  const root = new Element();
  root.dataset = { person, projectId: "1", appMode: "cloud" };
  const listeners = () => {};
  const document = {
    querySelector: (what) => (what === ".writer-app" ? root : what.includes("csrf") ? { value: "x", content: "x" } : null),
    createElement: () => new Element(),
    createElementNS: () => new Element(),
    createTextNode: () => new Element(),
    head: new Element(),
    body: new Element(),
    addEventListener: listeners,
    documentElement: { lang: "en" },
    visibilityState: "visible",
    cookie: "csrftoken=x",
  };
  const window = { localStorage: storage, addEventListener: listeners, setInterval: () => 0, setTimeout: (work, ms) => timers.push({ work, ms }), clearTimeout() {}, matchMedia: () => ({ matches: false, addEventListener() {} }), location: { href: "http://x/" } };
  const context = vm.createContext({
    window, document, fetch, navigator: { locks }, crypto, URL, URLSearchParams, AbortSignal, AbortController, console: { error() {}, warn() {} }, localStorage: storage,
    setTimeout: (work, ms) => setTimeout(work, Math.min(ms, 1)), clearTimeout, Element, HTMLElement: Element,
  });
  const loaded = new Map();
  const load = (name) => {
    if (!loaded.has(name)) {
      const source = fs.readFileSync(path.join(__dirname, "../src", `${name}.ts`), "utf8");
      const { outputText } = ts.transpileModule(source, {
        compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
      });
      const module = { exports: {} };
      loaded.set(name, module.exports);
      vm.runInContext(`(function (exports, require) {${outputText}\n})`, context)(module.exports, (other) =>
        // Monaco's own comparison is not needed: nobody compares here.
        other.startsWith("./") && other !== "./monaco-diff" ? load(other.slice(2)) : {},
      );
    }
    return loaded.get(name);
  };
  const { FileSaving } = load("file-saving");
  const saving = new FileSaving({ editor, before: new Element(), onState() {}, onCopied: async () => {}, onGone: async () => {}, address: () => "" });
  const live = {
    unsaved: false, content: screen, version: "v1", versions: new Set(["v1"]), neverSent: false,
    state: { room: "r1", state: "letters" }, takenUp: [], stop() {},
    takeUp(kept) {
      if (kept.room !== "r1") return false;
      this.takenUp.push(kept.state);
      return true;
    },
  };
  Object.assign(saving, { live, path: FILE });
  open.push(saving);
  const kept = () => [...storage.items.values()].map((item) => JSON.parse(item)).filter((one) => one.text !== undefined);
  /** The time of `ms` is over for whoever waits so long. */
  const pass = async (ms) => {
    for (const timer of timers.splice(0)) timer.ms === ms ? timer.work() : timers.push(timer);
    await settle();
  };
  return { editor, saving, live, saves, kept, waiting, pass, storage, living };
}

/** A question that stands looks again and again: it ends with its page. */
const open = [];
const closePages = () => open.splice(0).forEach((saving) => saving.put());

module.exports = { closePages, FILE, TEXT, Storage, settle, sharedPage };
