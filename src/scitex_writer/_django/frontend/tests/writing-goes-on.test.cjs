/**
 * The shared text ends while somebody types: the page opens the file for itself,
 * and what is typed stands where the person wrote it.
 */
const assert = require("node:assert/strict");
const test = require("node:test");
const { closePages, TEXT, Storage, settle, sharedPage } = require("./saving-page.cjs");

test.afterEach(closePages);

/** The page after its line was closed: all of the shared text is in the file. */
async function ended({ full = false, ...options } = {}) {
  const storage = new Storage();
  storage.full = full;
  const page = sharedPage({ ...options, storage });
  const done = page.saving.goOnAlone(page.live, false);
  await settle();
  const letGo = async (status = 200) => {
    // A read that failed for the moment is asked for once more: that one is answered too.
    let over = false;
    void done.then(() => (over = true));
    while (!over) {
      while (page.waiting.length) page.waiting.shift()(status);
      await new Promise((resolve) => setTimeout(resolve, 1));
    }
    await settle();
  };
  return { ...page, letGo };
}

test("the cursor stays at the end of what was typed", async () => {
  // Arrange
  const { editor, letGo } = await ended();
  await letGo();
  // Act
  editor.type(" Mice.");
  // Assert
  assert.equal(editor.text, `${TEXT} Mice.`);
});

test("a selection stays", async () => {
  // Arrange
  const { editor, letGo } = await ended();
  [editor.from, editor.to] = [3, 9];
  // Act
  await letGo();
  // Assert
  assert.deepEqual([editor.from, editor.to], [3, 9]);
});

test("the cursor stays at its word when others wrote above it", async () => {
  // Arrange
  const { editor, letGo } = await ended({ onServer: `% new\n% lines\n${TEXT}` });
  editor.from = editor.to = TEXT.indexOf("sleep");
  await letGo();
  // Act
  editor.type("their ");
  // Assert
  assert.equal(editor.text, `% new\n% lines\n${TEXT.replace("sleep", "their sleep")}`);
});

test("the keys pressed during the change stand where they were typed", async () => {
  // Arrange
  const { editor, letGo } = await ended();
  editor.type(" Mice");
  editor.type(" slept.");
  // Act
  await letGo();
  // Assert
  assert.equal(editor.text, `${TEXT} Mice slept.`);
});

test("the keys pressed during the change are saved", async () => {
  // Arrange
  const { editor, saving, saves, letGo } = await ended();
  editor.type(" Mice slept.");
  await letGo();
  // Act
  await saving.settled();
  // Assert
  assert.deepEqual(saves, [`${TEXT} Mice slept.`]);
});

test("typing goes on behind the keys pressed during the change", async () => {
  // Arrange
  const { editor, letGo } = await ended({ onServer: `% new\n${TEXT}` });
  editor.type(" Mice");
  await letGo();
  // Act
  editor.type(" slept.");
  // Assert
  assert.equal(editor.text, `% new\n${TEXT} Mice slept.`);
});

test("the keys pressed during the change are in the browser at once", async () => {
  // Arrange
  const { editor, kept } = await ended();
  // Act
  editor.type(" Mice");
  // Assert
  assert.deepEqual(kept().map(({ text }) => text), [`${TEXT} Mice`]);
});

test("keys without a sure place stay in the browser, to be asked about", async () => {
  // Arrange
  const { editor, kept, letGo } = await ended({ onServer: TEXT.replace("sleep.", "rest.") });
  editor.from = editor.to = TEXT.indexOf("leep.");
  editor.type("low s");
  // Act
  await letGo();
  // Assert
  assert.deepEqual(kept().map(({ text }) => text), [TEXT.replace("sleep.", "slow sleep.")]);
});

test("keys stay in the browser when the file cannot be opened", async () => {
  // Arrange
  const { editor, kept, letGo } = await ended();
  editor.type(" Mice");
  // Act
  await letGo(500);
  // Assert
  assert.deepEqual([kept().map(({ text }) => text), editor.text], [[`${TEXT} Mice`], `${TEXT} Mice`]);
});

test("nothing is left in the browser once the keys are saved", async () => {
  // Arrange
  const { editor, saving, kept, letGo } = await ended();
  editor.type(" Mice");
  await letGo();
  // Act
  await saving.settled();
  // Assert
  assert.deepEqual(kept(), []);
});

test("a word that is being converted is waited for", async () => {
  // Arrange
  const { editor, letGo } = await ended();
  editor.on.start();
  editor.type("すいm");
  const over = letGo();
  await settle();
  const during = editor.text;
  editor.to = editor.from - 3;
  editor.type("睡眠");
  editor.on.end();
  // Act
  await over;
  // Assert
  assert.deepEqual([during, editor.text], [`${TEXT}すいm`, `${TEXT}睡眠`]);
});

for (const [why, options] of [
  ["knows nobody", { person: "" }],
  ["is full", { full: true }],
]) {
  test(`a browser that ${why} takes no key it could lose`, async () => {
    // Arrange
    const { editor } = await ended(options);
    // Act
    const taken = editor.type(" Mice");
    // Assert
    assert.equal(taken, false);
  });
}
