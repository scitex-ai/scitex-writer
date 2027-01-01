/** The comment box beside the PDF, in a browser that offers speech recognition. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const { JSDOM } = require("jsdom");
const ts = require("typescript");

function load(name, context) {
  const source = fs.readFileSync(path.join(__dirname, "../src", `${name}.ts`), "utf8");
  const compiled = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const exports = {};
  const require = (other) => load(other.replace("./", ""), context);
  vm.runInNewContext(compiled, { ...context, exports, require });
  return exports;
}

/** One comment, opened in its box; every button of the box pressed. */
function commented(lang = "en") {
  const { window } = new JSDOM(`<html lang="${lang}"></html>`);
  window.document.body.innerHTML = '<div id="bar"></div><div id="panel"></div>';
  const heard = { made: 0, started: 0 };
  class Speech {
    constructor() {
      heard.made++;
    }
    start() {
      heard.started++;
    }
    stop() {}
  }
  window.SpeechRecognition = window.webkitSpeechRecognition = Speech;
  const comment = { id: "one", page: 1, category: "issue", tool: "box", text: "" };
  const nothing = () => undefined;
  const controller = {
    setCategory: nothing, setTool: nothing, setMode: nothing, setAnnotationText: nothing,
    setAnnotationCategory: nothing, removeAnnotation: nothing,
    annotations: () => [comment], exportMarkdown: () => "",
  };
  const { document, Event, navigator } = window;
  const URL = { createObjectURL: () => "blob:here", revokeObjectURL: nothing };
  const context = { window, document, Event, navigator, console, queueMicrotask, URL, Blob };
  const panel = document.querySelector("#panel");
  load("annotation-ui", context)
    .mountAnnotationUI({ toolbar: document.querySelector("#bar"), panel, controller })
    .onAnnotate(comment);
  const box = panel.querySelector(".annot-row");
  const field = box.querySelector("textarea");
  for (const button of box.querySelectorAll("button")) button.click();
  /** Whether the browser asks before it closes the page. */
  const asks = () => !window.dispatchEvent(new Event("beforeunload", { cancelable: true }));
  const write = () => field.dispatchEvent(new Event("input"));
  const save = () => document.querySelector(".annot-export").click();
  return { heard, field, asks, write, save, said: panel.querySelector(".annot-only-here")?.textContent ?? "" };
}

test("the page never listens: what is spoken could leave the device", () => {
  const { heard } = commented();
  assert.deepEqual(heard, { made: 0, started: 0 });
});

test("the comment box does not speak of a microphone", () => {
  const { field } = commented();
  assert.doesNotMatch(field.placeholder, /\bmic/i);
});

for (const [lang, words] of [
  ["en", /only in this window.*Export/],
  ["ja", /この画面だけ.*書き出す/],
]) {
  test(`who writes a comment reads that it is kept nowhere (${lang})`, () => {
    const { said } = commented(lang);
    assert.match(said, words);
  });
}

test("closing the page asks while a comment is kept nowhere", () => {
  const { asks } = commented();
  assert.equal(asks(), true);
});

test("after the export the page closes without a question", () => {
  const { asks, save } = commented();
  save();
  assert.equal(asks(), false);
});

test("what is written after the export is asked for again", () => {
  const { asks, save, write } = commented();
  save();
  write();
  assert.equal(asks(), true);
});

/** The list beside a PDF whose comments are kept with the paper. */
function kept(comment = {}, lang = "en") {
  const { window } = new JSDOM(`<html lang="${lang}"></html>`);
  window.document.body.innerHTML = '<div id="bar"></div><div id="panel"></div>';
  const done = [];
  const nothing = () => undefined;
  const one = { id: "one", page: 1, category: "issue", tool: "box", text: "Why?", status: "open", me: false, name: "Bob", agent: false, ...comment };
  const items = [one];
  const controller = {
    setCategory: nothing, setTool: nothing, setMode: nothing, setAnnotationText: nothing,
    setAnnotationCategory: nothing, removeAnnotation: nothing, exportMarkdown: () => "",
    keepsComments: true, annotations: () => items,
    setAnnotationStatus: (id, status) => done.push([id, status]),
  };
  const { document, Event, navigator } = window;
  const context = { window, document, Event, navigator, console, queueMicrotask };
  const panel = document.querySelector("#panel");
  const list = load("annotation-ui", context).mountAnnotationUI({ toolbar: document.querySelector("#bar"), panel, controller });
  const asks = () => !window.dispatchEvent(new Event("beforeunload", { cancelable: true }));
  const said = () => panel.querySelector(".annot-only-here").textContent;
  return { panel, list, items, one, done, asks, said, document };
}

test("a mark on an earlier PDF says that its place may have moved", () => {
  const said = [true, false].map((earlier) => kept({ earlier }).panel.querySelector(".annot-earlier")?.textContent);
  assert.deepEqual(said, ["Marked on an earlier PDF. The place may have moved.", undefined]);
});

test("a kept comment shows who wrote it", () => {
  const { panel } = kept();
  assert.equal(panel.querySelector(".annot-who").textContent, "Bob");
});

test("the words of an agent are marked as such", () => {
  const { panel } = kept({ agent: true });
  assert.equal(panel.querySelector(".annot-who").textContent, "Bob (agent)");
});

test("the words of somebody else can be read, not changed or deleted", () => {
  const { panel } = kept();
  const found = [panel.querySelector(".annot-words").textContent, panel.querySelector("textarea, .annot-del")];
  assert.deepEqual(found, ["Why?", null]);
});

test("everybody can say that a comment is done", () => {
  const { panel, done } = kept();
  panel.querySelector(".annot-done").click();
  assert.deepEqual(done, [["one", "addressed"]]);
});

test("the page closes without a question when all is saved", () => {
  const { asks } = kept();
  assert.equal(asks(), false);
});

for (const state of ["saving", "failed", "refused"]) {
  test(`the page asks before it closes while comments are not saved (${state})`, () => {
    const { list, asks } = kept();
    list.setKeeping(state);
    assert.equal(asks(), true);
  });
}

for (const [lang, words] of [["en", /Not saved yet/], ["ja", /まだ保存できていません/]]) {
  test(`it says so when a comment did not reach the paper (${lang})`, () => {
    const { list, said } = kept({}, lang);
    list.setKeeping("failed");
    assert.match(said(), words);
  });
}

test("who is writing a comment does not lose the place when others wrote", () => {
  const { panel, list, one, items, document } = kept({ me: true });
  const box = panel.querySelector("textarea");
  box.focus();
  items.push({ ...one, id: "two" });
  list.refresh();
  assert.equal(document.activeElement, box);
});

test("the menu speaks Japanese on a Japanese page", () => {
  const { document } = kept({}, "ja");
  const words = document.querySelector("#bar").textContent;
  assert.doesNotMatch(words.replace(/Alt\+\d/g, ""), /[A-Za-z]/);
});
