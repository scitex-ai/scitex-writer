/**
 * Title and authors as plain values, read from and written to the two TeX files
 * of the paper (`00_shared/title.tex`, `00_shared/authors.tex`). A file that is
 * not in the usual form is not touched: `null`, and the page shows its text.
 */

export interface Author {
  name: string;
  /** One affiliation per entry. */
  affiliations: string[];
  corresponding: boolean;
}

export interface Authors {
  authors: Author[];
  /** E-mail address of the corresponding author. */
  email: string;
}

const TITLE_COMMANDS = ["\\newcommand{\\scitexmanuscripttitle}", "\\title"];

/** Index just behind the `}` that closes the `{` at `open`; -1 when none does. */
function closing(text: string, open: number): number {
  let depth = 0;
  for (let i = open; i < text.length; i++) {
    if (text[i] === "\\") i++;
    else if (text[i] === "%") {
      const end = text.indexOf("\n", i);
      if (end < 0) return -1;
      i = end;
    } else if (text[i] === "{") depth++;
    else if (text[i] === "}" && --depth === 0) return i + 1;
  }
  return -1;
}

/** `text` without its comments; the line end behind a comment goes too. */
function uncommented(text: string): string {
  return text.replace(/(^|[^\\])%[^\n]*(?:\n[ \t]*|$)/g, "$1");
}

const SPECIAL = "&%#_";

/** What a person typed, as TeX: `&`, `%`, `#` and `_` print as themselves. */
export function toTex(value: string): string {
  let result = "";
  let math = false;
  const text = value.replace(/\s+/g, " ").trim();
  const balanced = isBalanced(text);
  for (let i = 0; i < text.length; i++) {
    const char = text[i];
    if (char === "\\" && i + 1 < text.length) {
      result += char + text[++i];
      continue;
    }
    if (char === "$") math = !math;
    const escape =
      char === "%" || char === "#" ||
      (!math && SPECIAL.includes(char)) ||
      (!balanced && "{}".includes(char));
    if (char === "\\") result += "\\textbackslash{}";
    else if (!math && char === "^") result += "\\^{}";
    else if (!math && char === "~") result += "\\~{}";
    else result += escape ? `\\${char}` : char;
  }
  // One "$" alone opens a formula that never ends.
  return math ? result.replace(/(^|[^\\])\$(?=[^$]*$)/, "$1\\$") : result;
}

function isBalanced(text: string): boolean {
  let depth = 0;
  for (let i = 0; i < text.length; i++) {
    if (text[i] === "\\") i++;
    else if (text[i] === "{") depth++;
    else if (text[i] === "}" && --depth < 0) return false;
  }
  return depth === 0;
}

/** The TeX of a field, as a person reads it. LaTeX commands stay as they are. */
export function fromTex(tex: string): string {
  const value = uncommented(tex)
    .replace(/\\textbackslash\{\}/g, "\\")
    .replace(/\\([\^~])\{\}/g, "$1")
    .replace(/\\([&%#_])/g, "$1")
    .replace(/\s+/g, " ")
    .trim();
  // A lone "$" or brace, where it would be written with its backslash again.
  const plain = value.replace(/\\([${}])/g, "$1");
  return toTex(plain) === toTex(value) ? plain : value;
}

function titlePlace(text: string): [number, number] | null {
  for (const command of TITLE_COMMANDS) {
    const lines = text.split("\n");
    let offset = 0;
    for (const line of lines) {
      if (line.trimStart().startsWith(`${command}{`)) {
        const open = offset + line.indexOf(`${command}{`) + command.length;
        const end = closing(text, open);
        if (end > 0) return [open + 1, end - 1];
      }
      offset += line.length + 1;
    }
  }
  return null;
}

export function readTitle(text: string): string | null {
  const place = titlePlace(text);
  if (!place) return null;
  const value = text.slice(...place);
  // `\title{\scitexmanuscripttitle}` without the macro: its value is elsewhere.
  if (value.trim() === "\\scitexmanuscripttitle") return null;
  return fromTex(value);
}

export function writeTitle(text: string, title: string): string {
  const place = titlePlace(text);
  if (!place) return text;
  const [start, end] = place;
  const lines = text.slice(start, end).startsWith("%\n");
  const value = toTex(title);
  return text.slice(0, start) + (lines ? `%\n${value}\n` : value) + text.slice(end);
}

interface Command {
  name: string;
  option: string;
  value: string;
  start: number;
  end: number;
}

/** The commands of an authors file; null when it holds anything else. */
function commands(text: string): Command[] | null {
  const found: Command[] = [];
  let i = 0;
  while (i < text.length) {
    if (/\s/.test(text[i])) { i++; continue; }
    if (text[i] === "%") {
      const end = text.indexOf("\n", i);
      if (end < 0) break;
      i = end + 1;
      continue;
    }
    const match = /^\\(author|address|cortext)(?:\[([^\]]*)\])?\s*(?=\{)/.exec(text.slice(i));
    if (!match) return null;
    const open = i + match[0].length;
    const end = closing(text, open);
    if (end < 0) return null;
    found.push({
      name: match[1], option: (match[2] ?? "").trim(),
      value: text.slice(open + 1, end - 1), start: i, end,
    });
    i = end;
  }
  return found;
}

const CORRESPONDING = /\\corref\{[^}]*\}/;
const NOTE = /^Corresponding author\.(?:\s*Email:\s*(.*?))?$/;

export function readAuthors(text: string): Authors | null {
  const all = commands(text);
  if (!all || !all.some((command) => command.name === "author")) return null;
  const places = new Map<string, string>();
  let email = "";
  for (const { name, option, value } of all) {
    if (name === "address") places.set(option, fromTex(value));
    if (name !== "cortext") continue;
    const note = NOTE.exec(fromTex(value));
    if (!note) return null; // the author's own words: leave them alone
    email = note[1] ?? "";
  }
  const authors: Author[] = [];
  for (const { name, option, value } of all) {
    if (name !== "author") continue;
    const marks = option.split(",").map((mark) => mark.trim()).filter(Boolean);
    if (marks.some((mark) => !places.has(mark))) return null;
    const plain = value.replace(CORRESPONDING, "");
    if (/\\(?:fnref|tnoteref|corref|orcid)/.test(plain)) return null;
    authors.push({
      name: fromTex(plain),
      affiliations: marks.length ? marks.map((mark) => places.get(mark) as string)
        : places.has("") ? [places.get("") as string] : [],
      corresponding: CORRESPONDING.test(value),
    });
  }
  return { authors, email };
}

export function writeAuthors(text: string, { authors, email }: Authors): string {
  const all = commands(text);
  if (!all?.length) return text;
  const places: string[] = [];
  const lines = authors.map((author) => {
    const marks = author.affiliations
      .map((place) => toTex(place))
      .filter(Boolean)
      .map((place) => {
        if (!places.includes(place)) places.push(place);
        return places.indexOf(place) + 1;
      });
    const option = marks.length ? `[${marks.join(",")}]` : "";
    const mark = author.corresponding ? "\\corref{cor1}" : "";
    return `\\author${option}{${toTex(author.name)}${mark}}`;
  });
  if (places.length) lines.push("", ...places.map((place, i) => `\\address[${i + 1}]{${place}}`));
  if (authors.some((author) => author.corresponding)) {
    const address = toTex(email);
    lines.push("", `\\cortext[cor1]{Corresponding author.${address ? ` Email: ${address}` : ""}}`);
  }
  return text.slice(0, all[0].start) + lines.join("\n") + text.slice(all[all.length - 1].end);
}
