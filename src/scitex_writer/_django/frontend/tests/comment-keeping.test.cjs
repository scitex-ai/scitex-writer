/** What is written beside the PDF reaches the paper, in order, and is never lost on the way. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/comment-keeping.ts"), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;

/** A paper on a server whose answers can be held back, and timers run by hand. */
function scene() {
  const timers = new Map();
  let number = 0;
  const context = {
    exports: {},
    console: { warn() {} },
    setTimeout: (run) => (timers.set(++number, run), number),
    clearTimeout: (which) => timers.delete(which),
  };
  vm.runInNewContext(compiled, context);
  const kept = new Map();
  const said = [];
  const server = { away: false, status: 502, gate: Promise.resolve(), pdfs: {} };
  const asked = [];
  const ask = async (act) => {
    await server.gate;
    if (server.away) throw Object.assign(new Error("away"), { status: server.status });
    return act();
  };
  const address = {
    all: async () => {
      const answer = { comments: [...kept.values()].map((one) => ({ ...one })), pdfs: { ...server.pdfs } };
      asked.push("all");
      await server.gate;
      return answer;
    },
    add: (body) =>
      ask(() => {
        asked.push("add");
        const one = { ...body, id: `s${++number}`, name: "Ada", me: true, agent: false, at: 1 };
        kept.set(one.id, one);
        return one;
      }),
    edit: ({ id, answer, mark, ...change }) =>
      ask(() => {
        const one = Object.assign(kept.get(id), change);
        one.answers ??= [];
        if (answer && !one.answers.some((said) => said.mark === mark))
          one.answers.push({ text: answer, mark, name: "Ada", agent: false });
        if (server.loses) throw Object.assign(new Error("the reply was lost"), { status: 502 });
        return one;
      }),
    remove: (id) =>
      ask(() => {
        if (!kept.delete(id)) throw Object.assign(new Error("gone"), { status: 404 });
      }),
  };
  const keeping = new context.exports.CommentKeeping(address, (state) => said.push(state));
  const settle = () => new Promise((resolve) => setImmediate(resolve));
  const tick = async () => {
    const due = [...timers.values()];
    timers.clear();
    for (const run of due) run();
    await settle();
  };
  const texts = () => [...kept.values()].map((one) => one.text);
  return { keeping, kept, texts, said, asked, server, settle, tick };
}

const drawn = (id = "ann:1") => ({
  id,
  page: 1,
  anchor: { page: 1, pdfX: 1, pdfY: 2 },
  tool: "box",
  category: "issue",
  text: "",
  status: "open",
  source: "writer",
  ts: "2026-12-28T00:00:00Z",
});

test("the words typed after drawing are kept", async () => {
  const { keeping, texts, tick, settle } = scene();
  keeping.add("manuscript", drawn());
  await settle();
  keeping.change("ann:1", { text: "Why seven?" });
  await tick();
  assert.deepEqual(texts(), ["Why seven?"]);
});

test("words typed before the server has the comment are kept too", async () => {
  const { keeping, texts, server, settle } = scene();
  let open;
  server.gate = new Promise((resolve) => (open = resolve));
  keeping.add("manuscript", drawn());
  keeping.change("ann:1", { text: "Typed at once." });
  open();
  await settle();
  assert.deepEqual(texts(), ["Typed at once."]);
});

test("what was not saved is sent again", async () => {
  const { keeping, texts, server, tick, settle } = scene();
  server.away = true;
  keeping.add("manuscript", drawn());
  keeping.change("ann:1", { text: "Do not lose me." });
  await settle();
  server.away = false;
  await tick();
  assert.deepEqual(texts(), ["Do not lose me."]);
});

test("it says that something was not saved, and later that it was", async () => {
  const { keeping, said, server, tick, settle } = scene();
  server.away = true;
  keeping.add("manuscript", drawn());
  await settle();
  const then = said.at(-1);
  server.away = false;
  await tick();
  assert.deepEqual([then, said.at(-1), keeping.unsaved], ["failed", "saved", false]);
});

test("a comment deleted while it was on its way does not stay", async () => {
  const { keeping, kept, settle } = scene();
  keeping.add("manuscript", drawn());
  keeping.remove("ann:1");
  await settle();
  assert.equal(kept.size, 0);
});

test("a comment somebody else deleted meanwhile counts as deleted", async () => {
  const { keeping, kept, settle } = scene();
  keeping.add("manuscript", drawn());
  await settle();
  kept.clear();
  keeping.remove("ann:1");
  await settle();
  assert.equal(keeping.unsaved, false);
});

test("only the comments of this PDF are shown", async () => {
  const { keeping, settle } = scene();
  keeping.add("manuscript", drawn());
  keeping.add("manuscript.ja", drawn("ann:2"));
  await settle();
  const seen = await keeping.read("manuscript.ja", () => []);
  assert.deepEqual(Array.from(seen, (one) => one.id), ["ann:2"]);
});

test("a newer list does not take away words that are on their way", async () => {
  const { keeping, settle } = scene();
  keeping.add("manuscript", drawn());
  await settle();
  keeping.change("ann:1", { text: "Half a sen" });
  const [seen] = await keeping.read("manuscript", () => [drawn()]);
  assert.equal(seen.text, "Half a sen");
});

test("a newer list keeps a comment the server does not have yet", async () => {
  const { keeping, server, settle } = scene();
  server.away = true;
  keeping.add("manuscript", drawn());
  await settle();
  server.away = false;
  const seen = await keeping.read("manuscript", () => [drawn()]);
  assert.equal(seen.length, 1);
});

test("a comment another person deleted is gone from the newer list", async () => {
  const { keeping, kept, settle } = scene();
  keeping.add("manuscript", drawn());
  await settle();
  kept.clear();
  const seen = await keeping.read("manuscript", () => [drawn()]);
  assert.equal(seen.length, 0);
});

test("an answer that is older than the words here does not bring old words back", async () => {
  const { keeping, server, settle, tick } = scene();
  keeping.add("manuscript", drawn());
  await settle();
  let open;
  server.gate = new Promise((resolve) => (open = resolve));
  const reading = keeping.read("manuscript", () => [drawn()]);
  keeping.change("ann:1", { text: "Newer." });
  server.gate = Promise.resolve();
  await tick();
  open();
  const [seen] = await reading;
  assert.equal(seen.text, "Newer.");
});

test("what the server refuses is not sent again by itself", async () => {
  const { keeping, asked, said, server, settle, tick } = scene();
  Object.assign(server, { away: true, status: 403 });
  keeping.add("manuscript", drawn());
  await settle();
  server.away = false;
  await tick();
  assert.deepEqual([asked, said.at(-1), keeping.unsaved], [[], "refused", true]);
});

test("a refused comment does not hide that others are saved", async () => {
  const { keeping, texts, server, settle } = scene();
  Object.assign(server, { away: true, status: 409 });
  keeping.add("manuscript", drawn());
  await settle();
  server.away = false;
  keeping.add("manuscript", { ...drawn("ann:2"), text: "The next one." });
  await settle();
  assert.deepEqual(texts(), ["The next one."]);
});

/** A mark drawn on the PDF "one", and the comments after `change`. */
async function afterwards(change) {
  const { keeping, server, settle } = scene();
  server.pdfs = { manuscript: "one" };
  keeping.shows();
  await keeping.read("manuscript", () => []);
  keeping.add("manuscript", drawn());
  await settle();
  change(server, keeping);
  return keeping.read("manuscript", () => []);
}

test("a mark on an earlier PDF is known as that once the new one is shown", async () => {
  const [mark] = await afterwards((server, keeping) => {
    server.pdfs = { manuscript: "two" };
    keeping.shows();
  });
  assert.equal(mark.earlier, true);
});

test("while the old PDF is still on the screen its marks are in their places", async () => {
  const [mark] = await afterwards((server) => (server.pdfs = { manuscript: "two" }));
  assert.equal(mark.earlier, false);
});

test("an answer from before the new PDF does not name it", async () => {
  const { keeping, server, kept } = scene();
  server.pdfs = { manuscript: "one" };
  let open;
  server.gate = new Promise((resolve) => (open = resolve));
  const late = keeping.read("manuscript", () => []);
  server.pdfs = { manuscript: "two" };
  keeping.shows();
  open();
  await late;
  await keeping.read("manuscript", () => []);
  keeping.add("manuscript", drawn());
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal([...kept.values()][0].build, "two");
});

const answersOf = (kept) => [...kept.values()].flatMap((one) => (one.answers ?? []).map(({ text }) => text));

test("answers reach the paper in their order", async () => {
  const { keeping, kept, settle } = scene();
  keeping.add("manuscript", drawn());
  keeping.answer("ann:1", "One cycle.");
  keeping.answer("ann:1", "Or two.");
  await settle();
  assert.deepEqual(answersOf(kept), ["One cycle.", "Or two."]);
});

test("an answer that was not saved is sent again, and stands there once", async () => {
  const { keeping, kept, server, tick, settle } = scene();
  keeping.add("manuscript", drawn());
  await settle();
  server.loses = true;
  keeping.answer("ann:1", "One cycle.");
  await settle();
  server.loses = false;
  await tick();
  assert.deepEqual([answersOf(kept), keeping.unsaved], [["One cycle."], false]);
});

test("an answer on its way is shown, and only once when the paper has it", async () => {
  const { keeping, server, settle } = scene();
  keeping.add("manuscript", drawn());
  await settle();
  server.loses = true;
  keeping.answer("ann:1", "One cycle.");
  await settle();
  const [comment] = await keeping.read("manuscript", () => []);
  assert.deepEqual(Array.from(comment.answers, ({ text }) => text), ["One cycle."]);
});

test("an answer to a comment that somebody has just deleted stays on the page", async () => {
  const { keeping, kept, server, settle } = scene();
  kept.set("b1", { id: "b1", paper: "manuscript", page: 1, text: "Why?", name: "Bob", me: false, at: 1 });
  await keeping.read("manuscript", () => []);
  kept.delete("b1");
  Object.assign(server, { away: true, status: 404 });
  keeping.answer("b1", "One cycle.");
  await settle();
  const [comment] = await keeping.read("manuscript", () => []);
  assert.deepEqual(Array.from(comment?.answers ?? [], ({ text }) => text), ["One cycle."]);
});
