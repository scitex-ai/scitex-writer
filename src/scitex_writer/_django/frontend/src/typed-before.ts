/**
 * What somebody typed before the page had the shared text, put into that text.
 *
 * Both began from the same text. The one place this person changed goes to where
 * it stands in the shared text by now. When others changed that very place, or
 * more than one around it, nobody can say where it belongs: then it is no change
 * of ours, and the person decides as with any other file.
 */

export interface Change {
  from: number;
  to: number;
  text: string;
}

/** The one place where `before` became `after`; nothing when they are the same. */
export function oneChange(before: string, after: string): Change | null {
  if (before === after) return null;
  const most = Math.min(before.length, after.length);
  let from = 0;
  while (from < most && before[from] === after[from]) from++;
  // A letter of two halves (an emoji, a rare kanji) stays whole.
  if (from > 0 && isFirstHalf(before.charCodeAt(from - 1))) from--;
  let end = 0;
  while (
    end < most - from &&
    before[before.length - 1 - end] === after[after.length - 1 - end]
  )
    end++;
  if (end > 0 && isSecondHalf(before.charCodeAt(before.length - end))) end--;
  return {
    from,
    to: before.length - end,
    text: after.slice(from, after.length - end),
  };
}

/** The change from `base` to `mine`, as a change of `shared`. Null: it has no sure place there. */
export function carried(
  base: string,
  shared: string,
  mine: string,
): Change | null {
  const own = oneChange(base, mine);
  if (!own) return null;
  const theirs = oneChange(base, shared);
  if (!theirs) return own;
  const longer = theirs.text.length - (theirs.to - theirs.from);
  const added = theirs.from === theirs.to;
  // Two who add at the same place: the one who comes stands behind.
  if (own.from > theirs.to || (added && own.from === theirs.to)) {
    return { ...own, from: own.from + longer, to: own.to + longer };
  }
  return own.to < theirs.from || (added && own.to === theirs.from) ? own : null;
}

/** `text` with `change` made in it. */
export function changed(text: string, { from, to, text: put }: Change): string {
  return text.slice(0, from) + put + text.slice(to);
}

/** Where the place `at` is after `change`: at the same word, or behind the one that took its place. */
export function movedBy(change: Change | null, at: number): number {
  if (!change || at <= change.from) return at;
  if (at >= change.to) return at + change.text.length - (change.to - change.from);
  return Math.min(at, change.from + change.text.length);
}

const isFirstHalf = (code: number): boolean => code >= 0xd800 && code < 0xdc00;
const isSecondHalf = (code: number): boolean => code >= 0xdc00 && code < 0xe000;
