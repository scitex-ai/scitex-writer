/** The line above a shared text: who else is here, and why it cannot be changed. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const { JSDOM } = require("jsdom");
const ts = require("typescript");

function line(lang = "en") {
  const { window } = new JSDOM(`<html lang="${lang}"><body><main></main></body></html>`);
  const { document } = window;
  const load = (name) => {
    const source = fs.readFileSync(path.join(__dirname, "../src", `${name}.ts`), "utf8");
    const compiled = ts.transpileModule(source, {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
    }).outputText;
    const exports = {};
    const require = (other) => (other === "./api" ? { keptTextAddress: (file) => file } : load(other.replace("./", "")));
    const requestAnimationFrame = () => 0;
    vm.runInNewContext(compiled, { document, window, exports, require, requestAnimationFrame });
    return exports;
  };
  const made = new (load("live-line").LiveLine)(document.querySelector("main"));
  return { made, shown: document.querySelector(".live-line"), stop: () => window.close() };
}

for (const [lang, said] of [["en", /ask the person who invited you/], ["ja", /招待した人に頼んでください/]])
  test(`who may only read is told why, and whom to ask (${lang})`, (t) => {
    const { made, shown, stop } = line(lang);
    t.after(stop);
    made.onlyReads(true);
    assert.deepEqual([shown.hidden, said.test(shown.textContent)], [false, true]);
  });

test("the line goes when the person may write", (t) => {
  const { made, shown, stop } = line();
  t.after(stop);
  made.onlyReads(true);
  made.onlyReads(false);
  assert.equal(shown.hidden, true);
});

test("that the line is cut is said first", (t) => {
  const { made, shown, stop } = line();
  t.after(stop);
  made.onlyReads(true);
  made.say("away");
  assert.match(shown.querySelector("p").textContent, /^The connection is cut/);
});

test("the names of others say what they are", (t) => {
  const { made, shown, stop } = line();
  t.after(stop);
  const writer = (name) => ({ name, agent: false, color: "#123456", at: "" });
  made.show(new Map([[1, writer("Ada")], [2, writer("Bob")]]), 1);
  assert.equal(shown.querySelector(".live-names").textContent, "Also here:Bob");
});
