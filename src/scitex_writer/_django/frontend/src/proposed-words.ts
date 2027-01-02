/** Which words of a paragraph a proposal takes out, and which it puts in. */

export interface ProposedPiece {
  text: string;
  kind: "same" | "new" | "gone";
}

/** Beyond this many pairs of words the paragraph is shown as one change. */
const MOST_PAIRS = 4_000_000;

/** A LaTeX command is one word; Japanese has no spaces, so the browser finds its words. */
function wordsOf(text: string): string[] {
  // An older browser compares letter by letter.
  const segmenter = "Segmenter" in Intl ? new Intl.Segmenter("ja", { granularity: "word" }) : null;
  return (text.match(/\\[A-Za-z]+\*?|\d+(?:[.,]\d+)*|[^\\\d]+|[\\\d]/g) ?? []).flatMap((part) =>
    /^(\\[A-Za-z]|\d)/.test(part)
      ? [part]
      : segmenter ? Array.from(segmenter.segment(part), ({ segment }) => segment) : Array.from(part),
  );
}

export function proposedPieces(before: string, after: string): ProposedPiece[] {
  const old = wordsOf(before);
  const now = wordsOf(after);
  let start = 0;
  while (start < old.length && start < now.length && old[start] === now[start]) start += 1;
  let end = 0;
  while (
    end < old.length - start && end < now.length - start &&
    old[old.length - 1 - end] === now[now.length - 1 - end]
  ) end += 1;

  const pieces: ProposedPiece[] = [];
  const add = (kind: ProposedPiece["kind"], words: string[]) => {
    const text = words.join("");
    if (!text) return;
    const last = pieces[pieces.length - 1];
    if (last?.kind === kind) last.text += text;
    else pieces.push({ kind, text });
  };
  add("same", old.slice(0, start));
  const a = old.slice(start, old.length - end);
  const b = now.slice(start, now.length - end);
  if (a.length * b.length > MOST_PAIRS) {
    add("gone", a);
    add("new", b);
  } else {
    // longest[i][j]: how many words a from i and b from j have in common.
    const longest = Array.from({ length: a.length + 1 }, () => new Uint32Array(b.length + 1));
    for (let i = a.length - 1; i >= 0; i -= 1)
      for (let j = b.length - 1; j >= 0; j -= 1)
        longest[i][j] = a[i] === b[j] ? longest[i + 1][j + 1] + 1 : Math.max(longest[i + 1][j], longest[i][j + 1]);
    let i = 0;
    let j = 0;
    while (i < a.length || j < b.length) {
      if (i < a.length && j < b.length && a[i] === b[j]) {
        add("same", [a[i]]);
        i += 1;
        j += 1;
      } else if (i < a.length && (j === b.length || longest[i + 1][j] >= longest[i][j + 1])) {
        add("gone", [a[i]]);
        i += 1;
      } else {
        add("new", [b[j]]);
        j += 1;
      }
    }
  }
  add("same", old.slice(old.length - end));
  return pieces;
}

/** Where the paragraph stands in the open text; -1 when it is not there exactly once. */
export function onlyPlace(text: string, paragraph: string): number {
  const at = text.indexOf(paragraph);
  return at >= 0 && text.indexOf(paragraph, at + 1) < 0 ? at : -1;
}
