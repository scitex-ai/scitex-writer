/**
 * Which lines of a section are the writer\x27s own: not the LaTeX lines a new
 * project puts around them (heading, bookmark, label, end of the abstract).
 */

/** First and last line of the own text, counted from 1. */
export interface OwnLines {
  first: number;
  last: number;
}

const NOTE = /^%% (-\*- coding: utf-8 -\*-|A sample text is not printed|To print one as it is)/;
const BOOKMARK = /^\s*\\pdfbookmark\[\d\]\{[^{}]*\}\{[^{}]*\}\s*$/;
const LABEL = /^\s*\\label\{[^{}]*\}\s*$/;
const SECTION = /^\\section\*?\{[^{}]*\}\s*(\\label\{[^{}]*\})?\s*$/;
const BEGIN = /^\\begin\{abstract\}\s*$/;
const END = /^\\end\{abstract\}\s*$/;
const SPACE = /^\\vspace\{1em\}\s*$/;
const LAST = /^%%%% EOF\s*$/;
const blank = (line: string | undefined): boolean => line !== undefined && !line.trim();

/** Null when the file has another shape: then all of it is shown. */
export function ownLines(text: string): OwnLines | null {
  const lines = text.split(/\r?\n/);
  let first = 0;
  while (blank(lines[first]) || NOTE.test(lines[first] ?? "") || BOOKMARK.test(lines[first] ?? "")) first += 1;
  const abstract = BEGIN.test(lines[first] ?? "");
  if (!abstract && !SECTION.test(lines[first] ?? "")) return null;
  first += 1;
  while (BOOKMARK.test(lines[first] ?? "") || LABEL.test(lines[first] ?? "")) first += 1;

  let last = lines.length - 1;
  while (last > first && blank(lines[last])) last -= 1;
  if (!LAST.test(lines[last])) return null;
  last -= 1;
  // One blank line belongs to the frame; more of them the writer has typed.
  if (abstract) {
    while (last > first && blank(lines[last])) last -= 1;
    if (!END.test(lines[last])) return null;
    last -= 1;
    if (last >= first && SPACE.test(lines[last])) last -= 1;
  } else {
    const label = last - Number(blank(lines[last]));
    if (label > first && LABEL.test(lines[label])) last = label - 1;
  }
  if (last > first && blank(lines[last])) last -= 1;
  if (last > first && blank(lines[first])) first += 1;
  if (last < first) return null;
  // Several headings in one file: the frame is not only around the text.
  if (lines.slice(first, last + 1).some((line) => SECTION.test(line) || BOOKMARK.test(line))) return null;
  return { first: first + 1, last: last + 1 };
}
