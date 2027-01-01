/**
 * Words of a shared text are in the browser while somebody types: a page that is
 * killed says no goodbye, and a dead line looks open.
 */
const assert = require("node:assert/strict");
const test = require("node:test");
const { closePages, FILE, TEXT, Storage, settle, sharedPage } = require("./saving-page.cjs");

test.afterEach(closePages);

const KEEP_AFTER_MS = 150;
const place = (page, kind = "\n(shared)") => `writer-unsaved:${JSON.stringify(["A", "1", FILE + kind])}:${page}`;

/** What the page `page` of this browser keeps of the shared text. */
function browserWith(page, { room = "r1", more = {} } = {}) {
  const storage = new Storage();
  const draft = { text: `${TEXT} Mice.`, version: "v1", began: TEXT, sent: [], at: 1, sure: true, room, state: "of before", ...more };
  storage.setItem(place(page), JSON.stringify(draft));
  return storage;
}

/** Somebody types into the shared text; the server has not said that it is saved. */
async function typed(options) {
  const page = sharedPage(options);
  page.editor.type(" Mice.");
  Object.assign(page.live, { unsaved: true, content: page.editor.text });
  await page.pass(KEEP_AFTER_MS);
  return page;
}

test("a word typed into the shared text is in the browser although the page was never left", async () => {
  // Arrange
  // Act
  const { kept } = await typed();
  // Assert
  assert.deepEqual(kept().map(({ text, room, state }) => [text, room, state]), [[`${TEXT} Mice.`, "r1", "letters"]]);
});

test("a letter somebody else typed is not kept here", async () => {
  // Arrange
  const page = sharedPage();
  page.editor.type(" Theirs.");
  // Act
  await page.pass(KEEP_AFTER_MS);
  // Assert
  assert.deepEqual(page.kept(), []);
});

test("nothing is left in the browser once the server has the shared text", async () => {
  // Arrange
  const { saving, live, kept } = await typed();
  live.unsaved = false;
  // Act
  saving.sharedIs(live, "saved");
  // Assert
  assert.deepEqual(kept(), []);
});

test("a full browser says that the shared text is on this screen only", async () => {
  // Arrange
  const storage = new Storage();
  storage.full = true;
  // Act
  const { saving } = await typed({ storage });
  // Assert
  assert.match(saving.line.words.textContent, /only on this screen/);
});

test("the words of a page that ended come into the same shared text letter by letter", async () => {
  // Arrange
  const { saving, live } = sharedPage({ storage: browserWith("before") });
  // Act
  await saving.offerNext();
  // Assert
  assert.deepEqual(live.takenUp, ["of before"]);
});

test("the words of a page that is open stay with it", async () => {
  // Arrange
  const { saving, live, storage } = sharedPage({ storage: browserWith("other"), living: new Set(["other"]) });
  // Act
  await saving.offerNext();
  // Assert
  assert.deepEqual([live.takenUp, [...storage.items.keys()]], [[], [place("other")]]);
});

test("a page that opens the file leaves the words of an open one alone", async () => {
  // Arrange
  const { saving, waiting, storage } = sharedPage({ storage: browserWith("other"), living: new Set(["other"]) });
  const opened = saving.open(FILE, false);
  await settle();
  // Act
  waiting.shift()(200);
  await opened;
  // Assert
  assert.deepEqual([...storage.items.keys()], [place("other")]);
});

test("words of another shared text are asked about, not put in", async () => {
  // Arrange
  const { saving, live } = sharedPage({ storage: browserWith("before", { room: "r0" }) });
  // Act
  await saving.offerNext();
  // Assert
  assert.deepEqual([live.takenUp, saving.drafts.asked(FILE).length], [[], 1]);
});

test("words that are asked about do not go by the clock any more", async () => {
  // Arrange
  const { saving, waiting, kept } = sharedPage({ storage: browserWith("before", { more: { told: Date.now() } }) });
  const opened = saving.open(FILE, false);
  await settle();
  // Act
  waiting.shift()(200);
  await opened;
  // Assert
  assert.deepEqual(kept().map(({ told }) => told), [undefined]);
});

test("the text the unsaved words began from is not forgotten by looking for others", async () => {
  // Arrange
  const { saving, live } = sharedPage({ storage: browserWith("before", { room: "r0" }) });
  Object.assign(saving, { began: TEXT });
  Object.assign(live, { unsaved: true, content: `${TEXT} Mice.` });
  // Act
  await saving.offerNext();
  // Assert
  assert.equal(saving.began, TEXT);
});
