/** The line that says who is editing, in a page of its own. */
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

function line(choices = {}) {
  const { window } = new JSDOM('<html lang="en"></html>');
  window.matchMedia = () => ({ matches: false });
  const context = { document: window.document, window, navigator: window.navigator, console, Intl };
  return new (load("in-use-line", context).InUseLine)(choices);
}

const HOUR = 3600;
const ada = (since) => ({
  mine: false, yourself: false, kind: "person", name: "Ada", since, until: since + 90,
});
const settle = () => new Promise((resolve) => setImmediate(resolve));

test("a hold of today is shown with its time only", () => {
  const shown = line();
  shown.show(ada(Date.now() / 1000), false, false);
  assert.match(shown.element.textContent, /^In use by Ada since \d\d:\d\d(?!\d)/);
});

test("a hold that began on another day is shown with its day", () => {
  const shown = line();
  const since = Date.now() / 1000 - 48 * HOUR;
  shown.show(ada(since), false, false);
  const day = new Date(since * 1000).getDate();
  assert.match(shown.element.textContent, new RegExp(`since \\D*0?${day}\\D+\\d\\d:\\d\\d`));
});

test("the minutes after midnight are those of the hour 00", () => {
  const shown = line();
  shown.show(ada(new Date(2027, 0, 5, 0, 7).getTime() / 1000), false, false);
  assert.match(shown.element.textContent, /\b00:07/);
});

test("after a take over that did not succeed the person can choose again", async () => {
  const hold = ada(Date.now() / 1000);
  const shown = line({ takeOver: async () => shown.show(hold, false, false) });
  shown.show(hold, false, false);
  shown.element.querySelector('[data-choice="takeOver"]').click();
  shown.element.querySelector('[data-choice="sureYes"]').click();
  await settle();
  assert.deepEqual([...shown.element.querySelectorAll("button")].map((b) => b.disabled), [false, false]);
});
