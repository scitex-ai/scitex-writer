/**
 * A reference inserted right behind a word the author typed: after "Figure "
 * comes `~\\ref{...}`, not a second "Figure~".
 */

const TYPED = /(?:figures?|figs?\.?|tables?|tabs?\.?|図|表)([\s~]*)$/i;
const OWN_WORD = /^(?:Figure|Table)~(?=\\ref\{)/;

/** `snippet` as it belongs behind `before`, the text of the line so far. */
export function withoutTypedWord(before: string, snippet: string): string {
  const typed = TYPED.exec(before);
  if (!typed || !OWN_WORD.test(snippet)) return snippet;
  return snippet.replace(OWN_WORD, typed[1] ? "" : "~");
}
