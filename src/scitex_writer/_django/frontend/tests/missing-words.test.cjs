/** Words of a kept text that are missing from the text of now go into it, and nothing of it goes. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/missing-words.ts"), "utf8");
const sandbox = { exports: {} };
vm.runInNewContext(
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText,
  sandbox,
);
const { withMissing } = sandbox.exports;

/** name, what the kept text began from, the kept one, the text now, what comes out, was something missing */
const CASES = [
  ["nothing changed since", "One.\n", "One. Two.\n", "One.\n", "One. Two.\n", true],
  ["they are there", "One.\n", "One. Two.\n", "One. Two.\n", "One. Two.\n", false],
  ["they are there, and another changed another line", "One.\nB\n", "One. Two.\nB\n", "One. Two.\nB and C\n", "One. Two.\nB and C\n", false],
  ["they are there, and another wrote behind them", "One.", "One. Two.", "One. Two. Three.", "One. Two. Three.", false],
  ["newer words at the same place", "One.", "One. Kept.", "One. Newer.", "One. Newer. Kept.", true],
  ["newer words at another place", "One.\nB\n", "One. Kept.\nB\n", "One.\nB newer\n", "One. Kept.\nB newer\n", true],
  ["a word was changed by both", "mice sleep", "rats sleep", "cats sleep", "cats rats sleep", true],
  ["words were deleted, nothing written: that is work too", "One. Two.", "One.", "One. Two. Three.", "One. Three.", true],
  ["Japanese", "眠り。", "眠り。夜。", "眠り。朝。", "眠り。朝。夜。", true],
  ["not known what it began from: a full stop stays with its word", undefined, "Kept.\nEnd", "New.\nEnd", "New. Kept.\nEnd", true],
  ["not known what it began from: a semicolon stays with its word", undefined, "Mice; well", "Cats sleep; well", "Cats sleep; Mice; well", true],
  ["what it began from is not known: nothing goes", undefined, "One.\nKept.\n", "One, changed.\n", "One, changed.\nKept.\n", true],
  ["what it began from is not known, all there", undefined, "One.\nKept.\n", "New.\nOne.\nKept.\n", "New.\nOne.\nKept.\n", false],
  ["other line ends", "One.\r\nB", "One. Two.\r\nB", "One.\nB", "One. Two.\nB", true],
  ["the line ends of now stay", "One.\nB", "One. Two.\nB", "One.\r\nB", "One. Two.\r\nB", true],
  ["two sentences at one place", "", "A wrote.", "B wrote.", "B wrote. A wrote.", true],
  ["a word became a part of itself", "One cat.", "One at.", "One cat. End.", "One at. End.", true],
  ["a short word stands inside another one", "One.", "One. at", "One. cat", "One. cat at", true],
  ["a short word that arrived", "One.", "One. at", "One. at", "One. at", false],
  ["all is new", "", "Kept.", "", "Kept.", true],
];
for (const [name, base, kept, now, text, missing] of CASES) {
  test(name, () => {
    const out = withMissing(now, kept, base);
    assert.deepEqual([out.text, out.missing], [text, missing]);
  });
}

const FORMATTING = [
  ["keep a whole paragraph-break removal pending beside an inline addition", "Alpha.\n\nBeta.\n", "Alpha.Beta.\n", "Alpha. note\n\nBeta.\n", "Alpha. note\n\nBeta.\n", true],
  ["keep a whole paragraph-break removal pending between concurrent additions", "Alpha.\n\nBeta.\n", "Alpha.Beta.\n", "Alpha. first\n\nsecond Beta.\n", "Alpha. first\n\nsecond Beta.\n", true],
  ["delete a blank line beside an inline addition", "Alpha\n\nBeta\n", "Alpha\nBeta\n", "Alpha note\n\nBeta\n", "Alpha note\nBeta\n", true],
  ["blank line already deleted beside an inline addition", "Alpha\n\nBeta\n", "Alpha\nBeta\n", "Alpha note\nBeta\n", "Alpha note\nBeta\n", false],
  ["delete a blank line before an intervening line", "Alpha\n\nBeta\n", "Alpha\nBeta\n", "Alpha\n\nnote\nBeta\n", "Alpha\nnote\nBeta\n", true],
  ["delete a blank line after an intervening line", "Alpha\n\nBeta\n", "Alpha\nBeta\n", "Alpha\nnote\n\nBeta\n", "Alpha\nnote\nBeta\n", true],
  ["blank line already deleted around an intervening line", "Alpha\n\nBeta\n", "Alpha\nBeta\n", "Alpha\nnote\nBeta\n", "Alpha\nnote\nBeta\n", false],
  ["keep both gaps around an intervening line when the deletion is ambiguous", "Alpha\n\nBeta\n", "Alpha\nBeta\n", "Alpha\n\nnote\n\nBeta\n", "Alpha\n\nnote\n\nBeta\n", true],
  ["blank line beside an inline addition", "Alpha\nBeta\n", "Alpha\n\nBeta\n", "Alpha note\nBeta\n", "Alpha note\n\nBeta\n", true],
  ["blank line beside an inserted line", "Alpha\nBeta\n", "Alpha\n\nBeta\n", "Alpha\nnote\nBeta\n", "Alpha\nnote\n\nBeta\n", true],
  ["blank line already before the inserted line", "Alpha\nBeta\n", "Alpha\n\nBeta\n", "Alpha\n\nnote\nBeta\n", "Alpha\n\nnote\nBeta\n", false],
  ["blank line already after the inline addition", "Alpha\nBeta\n", "Alpha\n\nBeta\n", "Alpha note\n\nBeta\n", "Alpha note\n\nBeta\n", false],
  ["added blank line", "Alpha\nBeta\n", "Alpha\n\nBeta\n", "Alpha\nBeta\n", "Alpha\n\nBeta\n", true],
  ["removed blank line", "Alpha\n\nBeta\n", "Alpha\nBeta\n", "Alpha\n\nBeta\n", "Alpha\nBeta\n", true],
  ["indentation", "Alpha\n  Beta\n", "Alpha\n\tBeta\n", "Alpha\n  Beta\n", "Alpha\n\tBeta\n", true],
  ["spacing beside words changed elsewhere", "Alpha Beta\nEnd.\n", "Alpha  Beta\nEnd.\n", "Alpha Beta\nNew.\n", "Alpha  Beta\nNew.\n", true],
  ["already present beside newer words", "Alpha\nBeta\n", "Alpha\n\nBeta\n", "Alpha\n\nBeta newer\n", "Alpha\n\nBeta newer\n", false],
  ["another indentation is not the draft indentation", "Alpha\n  Beta\n", "Alpha\n\tBeta\n", "Alpha\n    Beta\n", "Alpha\n\tBeta\n", true],
  ["draft kept the original formatting", "Alpha\nBeta\n", "Alpha\nBeta\n", "Alpha\n\nBeta\n", "Alpha\n\nBeta\n", false],
  ["preserve current CRLF", "Alpha\nBeta\n", "Alpha\n\nBeta\n", "Alpha\r\nBeta\r\n", "Alpha\r\n\r\nBeta\r\n", true],
  ["CRLF is equivalent to LF", "Alpha\nBeta\n", "Alpha\n\nBeta\n", "Alpha\r\n\r\nBeta\r\n", "Alpha\r\n\r\nBeta\r\n", false],
  ["without a base, added blank line", undefined, "Alpha\n\nBeta\n", "Alpha\nBeta\n", "Alpha\n\nBeta\n", true],
  ["without a base, removed blank line", undefined, "Alpha\nBeta\n", "Alpha\n\nBeta\n", "Alpha\nBeta\n", true],
  ["without a base, different indentation and newer words", undefined, "Alpha\n\tBeta\n", "New.\nAlpha\n  Beta\n", "New.\nAlpha\n\tBeta\n", true],
  ["without a base, matching formatting and newer words", undefined, "Alpha\n\nBeta\n", "New.\nAlpha\n\nBeta\n", "New.\nAlpha\n\nBeta\n", false],
];
for (const [name, base, kept, now, text, missing] of FORMATTING) {
  test(`formatting: ${name}`, () => {
    const out = withMissing(now, kept, base);
    assert.deepEqual([out.text, out.missing], [text, missing]);
  });
}

test("no word of the text of now is ever lost, and no kept one", () => {
  let seed = 7;
  const dice = (most) => (seed = (seed * 48271) % 2147483647) % most;
  const put = (text, word) => {
    const words = text.split(" ");
    words.splice(dice(words.length + 1), 0, word);
    return words.join(" ");
  };
  for (let play = 0; play < 500; play++) {
    let [base, count] = ["a b c d a b", 0];
    let [kept, now] = [base, base];
    for (let n = 0; n < 4; n++) {
      kept = put(kept, `k${count}`);
      now = put(now, `n${count++}`);
    }
    for (const began of [base, undefined]) {
      const words = withMissing(now, kept, began).text.split(/\s+/);
      for (let n = 0; n < count; n++) for (const word of [`k${n}`, `n${n}`])
        assert.equal(words.filter((one) => one === word).length, 1, `${word}: ${now} | ${kept}`);
    }
  }
});

test("a long text is quick", () => {
  const long = Array.from({ length: 20000 }, (_, n) => `word${n % 900}`).join(" ");
  const begun = Date.now();
  withMissing(`${long} newer`, `kept ${long}`, long);
  assert.ok(Date.now() - begun < 1000);
});

/** The best of three, in ms: a slow method is slow each time, a busy machine is not. */
const quickest = (work) =>
  Math.min(
    ...[1, 2, 3].map(() => {
      const start = performance.now();
      work();
      return performance.now() - start;
    }),
  );

/** 5000 words from a small vocabulary, as a paper has them; `share` of them is another word. */
function longText(share) {
  let state = 1;
  const next = (below) => {
    state = (state * 1103515245 + 12345) % 2147483648;
    return Math.floor((state / 2147483648) * below);
  };
  const words = Array.from({ length: 5000 }, () => `word${next(900)}`);
  const other = words.map((word) => (next(100) < share ? `other${next(999)}` : word));
  return [words.join(" "), other.join(" ")];
}

for (const share of [1, 10, 30, 100]) {
  test(`5000 words are compared in no time when ${share} % are others`, () => {
    const [began, now] = longText(share);
    const kept = began.replace(" ", " mine ");
    assert.ok(quickest(() => withMissing(now, kept, undefined)) < 200);
  });
}

test("in a long text that others changed a lot, the missing word is found", () => {
  const [began, now] = longText(30);
  assert.ok(withMissing(now, began.replace(" ", " mine "), began).text.includes("mine"));
});

test("in a long text that others changed a lot, a word that is there is not asked about", () => {
  const [began, now] = longText(30).map((text) => `Nobody changed this. ${text}`);
  const withMine = (text) => text.replace("this.", "this mine.");
  assert.equal(withMissing(withMine(now), withMine(began), began).missing, false);
});

/** name, what the kept text began from, the kept one, the text now, what comes out, is it asked about */
test("words of others that the person has taken over already come once", () => {
  const out = withMissing("One. Bobs.", "One. Bobs. Mine.", "One.");
  assert.deepEqual([out.text, out.missing], ["One. Bobs. Mine.", true]);
});

const DELETIONS = [
  ["deleted words stand there again", "Mice sleep well. End.", "Mice sleep. End.", "New. Mice sleep well. End.", "New. Mice sleep. End.", true],
  ["a deleted sentence, and others wrote right beside it", "One. Two.", "One.", "One. Two. Three.", "One. Three.", true],
  ["the deletion is saved, and others wrote elsewhere", "Mice sleep well. End.", "Mice sleep. End.", "New. Mice sleep. End.", "New. Mice sleep. End.", false],
  ["the deletion is saved, and others wrote at its place", "Mice sleep well. End.", "Mice sleep. End.", "Mice sleep deeply. End.", "Mice sleep deeply. End.", false],
  ["only a line end was deleted", "One.\n\nTwo.", "One.Two.", "One.\n\nTwo. Three.", "One.Two. Three.", true],
  ["others wrote inside the deleted words", "One. Two words. End.", "One. End.", "One. Two fine words. End.", "One. fine End.", true],
  ["others wrote inside deleted Japanese words", "前。よく眠る。終わり。", "前。終わり。", "前。よくよく深く眠る。終わり。", "前。よく深く終わり。", true],
  ["others wrote inside a deleted paragraph: it stays one of its own", "One.\n\nTwo words here.\n\nEnd.", "One.\n\nEnd.", "One.\n\nTwo fine words here.\n\nEnd.", "One.\n\nfine\n\nEnd.", true],
  ["others wrote twice inside the deleted words", "One. Two words here. End.", "One. End.", "One. Two bob2 words v8 here. End.", "One. bob2 v8 End.", true],
  ["others wrote behind a deleted paragraph", "One.\n\nTwo.\n\nEnd.", "One.\n\nEnd.", "One.\n\nTwo.\n\nThree.\n\nEnd.", "One.\n\nThree.\n\nEnd.", true],
  ["others wrote a line inside deleted lines", "One.\nTwo.\nSix.\nEnd.", "One.\nEnd.", "One.\nTwo.\nNew.\nSix.\nEnd.", "One.\nNew.\nEnd.", true],
  ["others put another word in the place of the deleted ones", "One. Two words. End.", "One. End.", "One. Seven. End.", "One. Seven. End.", false],
  ["Japanese words were deleted", "ネズミはよく眠る。終わり。", "ネズミは眠る。終わり。", "前。ネズミはよく眠る。終わり。", "前。ネズミは眠る。終わり。", true],
];
for (const [name, base, kept, now, text, missing] of DELETIONS) {
  test(`deletion: ${name}`, () => {
    const out = withMissing(now, kept, base);
    assert.deepEqual([out.text, out.missing], [text, missing]);
  });
}

/** name, what the kept text began from, the kept one, the text now, does the kept one lack words of now */
const SHORTER = [
  ["a word stands there that it has not", undefined, "The drug is safe.", "The drug is not safe.", true],
  ["it is the same", undefined, "The drug is safe.", "The drug is safe.", false],
  ["only the line end is another", undefined, "The drug is safe.", "The drug is safe.\n", false],
  ["it has a word more, and lacks another", undefined, "The new drug is safe.", "The drug is not safe.", true],
  ["it only has a word more", undefined, "The new drug is safe.", "The drug is safe.", false],
  ["others wrote it: that is known", "The drug is safe.", "The drug is safe.", "The drug is not safe.", false],
];
for (const [name, base, kept, now, shorter] of SHORTER) {
  test(`shorter: ${name}`, () => {
    assert.equal(withMissing(now, kept, base).shorter, shorter);
  });
}

for (const [name, base] of [["known", true], ["not known", false]]) {
  test(`1500 added words are found in no time, the beginning ${name}`, () => {
    const began = longText(0)[0];
    const kept = `${began} ${Array.from({ length: 1500 }, (_, n) => `w${n}`).join(" ")}`;
    assert.ok(quickest(() => withMissing(`New. ${began}`, kept, base ? began : undefined)) < 200);
  });
}
