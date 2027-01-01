/** Of a shared text the browser keeps the letters the file lacks, and they come back once. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");
const Y = require("yjs");

const source = fs.readFileSync(path.join(__dirname, "../src/kept-letters.ts"), "utf8");
const sandbox = { exports: {}, require: () => Y, btoa, atob, Uint8Array };
vm.runInNewContext(
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText,
  sandbox,
);
const { keptLetters, takeUpLetters } = sandbox.exports;

const PAPER = "We measured sleep in mice. ".repeat(400);
const textOf = (doc) => doc.getText("text").toString();

/** A page whose paper is in the file, and the room of the server that has it. */
function shared() {
  const [page, room] = [new Y.Doc(), new Y.Doc()];
  page.getText("text").insert(0, PAPER);
  Y.applyUpdate(room, Y.encodeStateAsUpdate(page));
  const inFile = Y.decodeStateVector(Y.encodeStateVector(page));
  return { page, room, inFile };
}

test("letters the file lacks come into the room", () => {
  // Arrange
  const { page, room, inFile } = shared();
  page.getText("text").insert(3, "often ");
  // Act
  takeUpLetters(room, keptLetters(page, inFile));
  // Assert
  assert.equal(textOf(room), textOf(page));
});

test("taken up twice, they stand there once", () => {
  // Arrange
  const { page, room, inFile } = shared();
  page.getText("text").insert(3, "often ");
  const kept = keptLetters(page, inFile);
  takeUpLetters(room, kept);
  // Act
  takeUpLetters(room, kept);
  // Assert
  assert.equal(textOf(room), textOf(page));
});

test("what was deleted since goes in the room too", () => {
  // Arrange
  const { page, room, inFile } = shared();
  page.getText("text").delete(0, 3);
  // Act
  takeUpLetters(room, keptLetters(page, inFile));
  // Assert
  assert.equal(textOf(room), textOf(page));
});

test("a long paper is not kept once more with each word", () => {
  // Arrange
  const { page, inFile } = shared();
  page.getText("text").insert(3, "often ");
  // Act
  const { length } = keptLetters(page, inFile);
  // Assert
  assert.ok(length < 200, `${length} letters`);
});

test("before the server named what it has, everything is kept", () => {
  // Arrange
  const { page } = shared();
  const room = new Y.Doc();
  // Act
  takeUpLetters(room, keptLetters(page, new Map()));
  // Assert
  assert.equal(textOf(room), PAPER);
});

for (const [what, change] of [
  ["letters", (text) => text.insert(PAPER.length, " Mice.")],
  ["a deletion", (text) => text.delete(0, 3)],
]) {
  test(`${what} the room has no place for are not called taken up`, () => {
    // Arrange: the room does not have what they stand beside
    const { page, inFile } = shared();
    change(page.getText("text"));
    // Act
    const taken = takeUpLetters(new Y.Doc(), keptLetters(page, inFile));
    // Assert
    assert.equal(taken, false);
  });
}
