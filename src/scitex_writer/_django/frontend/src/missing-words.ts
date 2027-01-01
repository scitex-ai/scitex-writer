/**
 * Which edits in a kept text are missing from the text of now, and that text
 * with them in it.
 *
 * Three texts: what the kept one began from, the kept one, and the text of now.
 * Only what the person changed in the kept one goes in, a deletion too. Where
 * others wrote at the same place, theirs stays and the kept words stand behind it.
 */

export interface WithMissing {
  text: string;
  /** An edit to words or formatting still needs to be recovered. */
  missing: boolean;
  /** A formatting edit needs the person's choice before it can be applied. */
  unresolved: boolean;
  /**
   * The text of now has words the kept one has not, and nobody can say whether the
   * person deleted them or others wrote them: what it began from is not known.
   */
  shorter: boolean;
}

/** Without a known `base`, recover formatting and added words, and keep the words of `now`. */
export function withMissing(now: string, kept: string, base?: string): WithMissing {
  const [here, own] = [parts(now), parts(kept)];
  const began = base === undefined ? shared(here, own) : parts(base);
  const [inHere, inOwn] = [places(began, here), places(began, own)];
  const text: string[] = [];
  let [missing, shorter, unresolved] = [false, false, false];
  let [from, fromHere, fromOwn] = [0, 0, 0];
  for (let at = 0; at <= began.length; at++) {
    const end = at === began.length;
    if (!end && (inHere[at] < 0 || inOwn[at] < 0)) continue;
    const [toHere, toOwn] = end ? [here.length, own.length] : [inHere[at], inOwn[at]];
    const before = began.slice(from, at).join("");
    const theirs = here.slice(fromHere, toHere).join("");
    const mine = own.slice(fromOwn, toOwn).join("");
    if (base === undefined && theirs.trim() && !stands(here.slice(fromHere, toHere), own.slice(fromOwn, toOwn))) shorter = true;
    // Compare formatting as written, before word matching trims the spaces.
    if (
      mine !== theirs &&
      (base === undefined || mine !== before) &&
      !/\S/.test(before + theirs + mine)
    ) {
      text.push(mine);
      missing = true;
    } else if (
      base !== undefined &&
      mine !== before &&
      Math.max(before.length, mine.length) >= 2 &&
      /^\n*$/.test(before) &&
      /^\n*$/.test(mine) &&
      /\S/.test(theirs)
    ) {
      const leading = theirs.startsWith("\n") ? here[fromHere].length : 0;
      const trailing = theirs.endsWith("\n") ? here[toHere - 1].length : 0;
      const longest = Math.max(leading, trailing);
      const inside = theirs.slice(leading, theirs.length - trailing);
      const internalGap = inside
        .match(/\n+/g)
        ?.some((gap) => gap.length > mine.length);
      if (mine.length > before.length && longest < mine.length) {
        // Add the blank line after the inserted text if neither side has it.
        text.push(theirs + "\n".repeat(mine.length - trailing));
        missing = true;
      } else if (
        mine.length < before.length &&
        (longest > mine.length || internalGap)
      ) {
        missing = true;
        // A longer or second gap may belong to the concurrent edit, and
        // removing the entire gap may join somebody else's words.
        if (
          !mine.length ||
          internalGap ||
          longest > before.length ||
          (leading > mine.length && trailing > mine.length)
        ) {
          text.push(theirs);
          unresolved = true;
        } else if (leading > mine.length)
          text.push(theirs.slice(leading - mine.length));
        else
          text.push(theirs.slice(0, theirs.length - (trailing - mine.length)));
      } else text.push(theirs);
    } else if (theirs === before && !mine.trim()) {
      text.push(mine);
      if (before.trim() && base !== undefined) missing = true;
    } else if (base !== undefined && !mine.trim() && stillThere(began.slice(from, at), here.slice(fromHere, toHere))) {
      // Others wrote beside the words the person deleted: only those go.
      const words = trimmed(began.slice(from, at));
      const first = fromHere + runAt(words, here.slice(fromHere, toHere));
      text.push(cut(text.slice(-8).join(""), here, fromHere, toHere, words.map((_, n) => first + n)));
      missing = true;
    } else if (base !== undefined && !mine.trim() && began.slice(from, at).some((part, n) => WORD.test(part) && inHere[from + n] >= 0)) {
      // Others wrote between the words the person deleted: theirs stay.
      text.push(cut(text.slice(-8).join(""), here, fromHere, toHere, inHere.slice(from, at)));
      missing = true;
    }
    else if (mine === before || !mine.trim() || stands(own.slice(fromOwn, toOwn), here.slice(fromHere, toHere))) text.push(theirs);
    else if (stands(here.slice(fromHere, toHere), own.slice(fromOwn, toOwn))) {
      text.push(mine); // the person has theirs in it already
      missing = true;
    } else {
      const twice = /^[.,;:!?。、]/.test(mine) && theirs.endsWith(mine[0]);
      const added = twice ? mine.slice(1) : mine; // the sign between them stands there once
      const gap = /[\w.,;:!?)}]$/.test(theirs) && /^\w/.test(added) ? " " : "";
      text.push(theirs === before ? mine : theirs + gap + added);
      if (mine.trim()) missing = true;
    }
    if (!end) text.push(began[at]);
    [from, fromHere, fromOwn] = [at + 1, toHere + 1, toOwn + 1];
  }
  const all = text.join("");
  return { text: now.includes("\r\n") ? all.replace(/\n/g, "\r\n") : all, missing, shorter, unresolved };
}

const WORD = /[\p{L}\p{N}]/u;

/** Fewer letters can stand in the words of somebody else by chance: rather one question too many. */
const BY_CHANCE = 4;

/** Whether the words of `mine` stand in `theirs` one after another, none of them as a part of another. */
function stands(mine: string[], theirs: string[]): boolean {
  const words = trimmed(mine);
  if (words.join("") === theirs.join("").trim()) return true;
  if (words.join("").length < BY_CHANCE) return false;
  return runAt(words, theirs) >= 0;
}

/** Whether words the person deleted stand in `theirs`. */
function stillThere(gone: string[], theirs: string[]): boolean {
  const words = trimmed(gone);
  return words.length > 0 && runAt(words, theirs) >= 0;
}

/** Stands for a word that goes. No text of a paper has this sign. */
const GONE = "\0";

/**
 * The parts of `here` between `from` and `to` without the words at `gone`. Of the spaces
 * around them the widest stays: a paragraph is still one, and two words do not become one.
 */
function cut(before: string, here: string[], from: number, to: number, gone: number[]): string {
  const away = new Set(gone);
  const piece = here
    .slice(from, to)
    .map((part, n) => (away.has(from + n) && part.trim() ? GONE : part))
    .join("");
  const behind = here.slice(to, to + 8).join("");
  return piece.replace(/\s*\0[\s\0]*/g, (run, at: number) => {
    const space = run.split(GONE).reduce((one, other) => (width(other) > width(one) ? other : one));
    const [left, right] = [before + piece.slice(0, at), piece.slice(at + run.length) + behind];
    const beside = Math.max(left ? width(/\s*$/.exec(left)![0]) : Infinity, width(/^\s*/.exec(right)![0]));
    if (beside >= width(space) && beside > 0) return "";
    return space || (/\w$/.test(left) && /^\w/.test(right) ? " " : "");
  });
}

/** A line end is wider than any spaces. */
function width(space: string): number {
  return space ? 2 * space.split("\n").length - 1 : 0;
}

function trimmed(parts: string[]): string[] {
  let [from, to] = [0, parts.length];
  while (from < to && !parts[from].trim()) from++;
  while (to > from && !parts[to - 1].trim()) to--;
  return parts.slice(from, to);
}

/** Where `words` stand in `parts` one after another; -1 when they do not. */
function runAt(words: string[], parts: string[]): number {
  return parts.findIndex((_, at) => words.every((word, n) => parts[at + n] === word));
}

/**
 * Words, spaces and signs; each letter of a script that has no spaces.
 * Keep consecutive line ends together so alignment cannot split a blank line.
 */
function parts(text: string): string[] {
  return text.replace(/\r\n/g, "\n").match(/[\w\\]+|[^\S\n]+|\n+|[^]/gu) ?? [];
}

/** What both have, in its order. A sign behind two different words is not the same one. */
function shared(one: string[], other: string[]): string[] {
  const at = places(one, other);
  const both = new Set(at);
  return one.filter((part, n) => {
    if (at[n] < 0) return false;
    return n === 0 || at[n] === 0 || /^[\w\\\s]/.test(part) || at[n - 1] >= 0 || both.has(at[n] - 1);
  });
}

/** Longer pieces than this are cut at rare runs of parts first: the exact way costs the square of the differences. */
const SHORT = 300;
const RUN = 4;
/** More differences than this in one piece: it is another text there. */
const MOST = 150;

/** For each part of `one` its place in `other`, always rising; -1 when it is not there. */
function places(one: string[], other: string[]): number[] {
  const found = new Array<number>(one.length).fill(-1);
  const pieces = [[0, one.length, 0, other.length]];
  for (let piece = pieces.pop(); piece; piece = pieces.pop()) {
    let [from, to, start, end] = piece;
    while (from < to && start < end && one[from] === other[start]) found[from++] = start++;
    while (to > from && end > start && one[to - 1] === other[end - 1]) found[--to] = --end;
    if (from === to || start === end) continue;
    const fixed = to - from + end - start > SHORT ? rare(one, other, from, to, start, end) : [];
    if (!fixed.length) shortest(one, other, from, to, start, end, found);
    else {
      for (const [at, there] of fixed) {
        pieces.push([from, at, start, there]);
        [from, start] = [at, there];
      }
      pieces.push([from, to, start, end]);
    }
  }
  return found;
}

/** Runs of parts that stand once in both pieces, as many as keep their order. */
function rare(one: string[], other: string[], from: number, to: number, start: number, end: number): number[][] {
  const once = (parts: string[], first: number, last: number) => {
    const seen = new Map<string, number>();
    for (let at = first; at + RUN <= last; at++) {
      const run = parts.slice(at, at + RUN).join("\n");
      seen.set(run, seen.has(run) ? -1 : at);
    }
    return seen;
  };
  const there = once(other, start, end);
  // The longest rising row: `ends` has the best last pair for each length.
  const ends: { pair: number[]; before: number }[][] = [];
  for (const [run, at] of once(one, from, to)) {
    const place = there.get(run) ?? -1;
    if (at < 0 || place < 0) continue;
    let [low, high] = [0, ends.length];
    while (low < high) {
      const middle = (low + high) >> 1;
      if (ends[middle][ends[middle].length - 1].pair[1] < place) low = middle + 1;
      else high = middle;
    }
    (ends[low] ??= []).push({ pair: [at, place], before: low ? ends[low - 1].length - 1 : -1 });
  }
  const row: number[][] = [];
  for (let at = ends.length - 1, step = (ends[at]?.length ?? 0) - 1; at >= 0; at--) {
    row.push(ends[at][step].pair);
    step = ends[at][step].before;
  }
  return row.reverse();
}

/** The fewest differences of one piece (Myers). */
function shortest(one: string[], other: string[], start: number, endOne: number, begin: number, endOther: number, found: number[]): void {
  const [n, m] = [endOne - start, endOther - begin];
  const most = Math.min(n + m, MOST);
  const middle = most + 1;
  const far = new Int32Array(2 * most + 3);
  const trace: Int32Array[] = [];
  for (let d = 0; d <= most; d++) {
    // Row `d` holds the places for k from -d-1 to d+1.
    trace.push(far.slice(middle - d - 1, middle + d + 2));
    for (let k = -d; k <= d; k += 2) {
      const down = k === -d || (k !== d && far[middle + k - 1] < far[middle + k + 1]);
      let x = down ? far[middle + k + 1] : far[middle + k - 1] + 1;
      while (x < n && x - k < m && one[start + x] === other[begin + x - k]) x++;
      far[middle + k] = x;
      if (x >= n && x - k >= m) return back(trace, n, m, start, begin, found);
    }
  }
}

function back(trace: Int32Array[], n: number, m: number, start: number, begin: number, found: number[]): void {
  let [x, y] = [n, m];
  for (let d = trace.length - 1; d >= 0; d--) {
    const far = trace[d];
    const middle = d + 1;
    const k = x - y;
    const down = k === -d || (k !== d && far[middle + k - 1] < far[middle + k + 1]);
    const before = down ? k + 1 : k - 1;
    const [toX, toY] = [far[middle + before], far[middle + before] - before];
    while (x > toX && y > toY && x > 0 && y > 0) found[start + --x] = begin + --y;
    [x, y] = [toX, toY];
  }
}
