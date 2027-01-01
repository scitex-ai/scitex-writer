/** The paper is white, whatever colour the page around it has; dark is a choice. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/pdf-theme.ts"), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;

/** The module on a page of this theme, in a browser that remembers `chosen`. */
function on(theme, chosen) {
  const kept = new Map(chosen ? [["writer.pdf-theme", chosen]] : []);
  const sandbox = {
    exports: {},
    document: { documentElement: { dataset: { theme } } },
    localStorage: { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) },
  };
  vm.runInNewContext(compiled, sandbox);
  return sandbox.exports;
}

for (const [theme, chosen, dark] of [
  ["dark", null, false],
  ["light", null, false],
  ["dark", "auto", true],
  ["light", "dark", true],
  ["dark", "light", false],
]) {
  test(`a ${theme} page, chosen: ${chosen ?? "nothing"}`, () => {
    // Arrange
    const { effectivePdfDarkMode } = on(theme, chosen);
    // Act
    const made = effectivePdfDarkMode();
    // Assert
    assert.equal(made, dark);
  });
}

test("three presses of the button come back to white", () => {
  // Arrange
  const { cyclePdfThemeMode } = on("dark", null);
  // Act
  const modes = [1, 2, 3].map(() => cyclePdfThemeMode());
  // Assert
  assert.deepEqual(modes, ["dark", "auto", "light"]);
});
