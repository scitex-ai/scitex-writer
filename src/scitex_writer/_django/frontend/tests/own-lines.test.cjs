// Which lines of a section file are the writer\x27s own. The files of a new project,
// copied: the browser files are built and tested from this folder alone.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/own-lines.ts"), "utf8");
const module_ = { exports: {} };
vm.runInNewContext(ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText, { module: module_, exports: module_.exports });

/** The own text of a file, or null. */
function own(text) {
  const lines = module_.exports.ownLines(text);
  return lines && text.split("\n").slice(lines.first - 1, lines.last).join("\n");
}

const ABSTRACT = String.raw`%% -*- coding: utf-8 -*-
\begin{abstract}
  \pdfbookmark[1]{Abstract}{abstract}

Replace this text.

\vspace{1em}
\end{abstract}

%%%% EOF
`;
const SECTION = String.raw`%% -*- coding: utf-8 -*-

\section{Methods}

Replace this with your methods.

%%%% EOF
`;
const DATA = String.raw`%% -*- coding: utf-8 -*-
%% A sample text is not printed until you change it.
%% To print one as it is, add the line "%% keep" under its heading.
\pdfbookmark[1]{Data Availability Statement}{data_availability}

\section*{Data Availability Statement}

The data are available.

\label{data and code availability}

%%%% EOF
`;

for (const [name, text, words] of [
  ["the abstract", ABSTRACT, "Replace this text."],
  ["a section", SECTION, "Replace this with your methods."],
  ["a section with a label below", DATA, "The data are available."],
  ["a text of several paragraphs", SECTION.replace("Replace this with your methods.", "One.\n\nTwo.\n\\subsection{Mice}\nThree."), "One.\n\nTwo.\n\\subsection{Mice}\nThree."],
  ["an emptied abstract", ABSTRACT.replace("Replace this text.", ""), ""],
  ["an emptied section", SECTION.replace("Replace this with your methods.", ""), ""],
  ["a new line being typed at the end", SECTION.replace("methods.\n", "methods.\n\n"), "Replace this with your methods.\n"],
]) {
  test(`${name}: only the own text is shown`, () => assert.equal(own(text), words));
}

for (const [name, text] of [
  ["a file without a heading", "Only text.\n\n%%%% EOF\n"],
  ["a file with several headings", SECTION.replace("Replace", "\\section*{More}\nReplace")],
  ["a file with a comment of its own above", SECTION.replace("%% -*-", "%% Ask Hanako\n%% -*-")],
  ["a heading the text was joined to", SECTION.replace("{Methods}\n\n", "{Methods}")],
  ["an empty file", ""],
]) {
  test(`${name} is shown whole`, () => assert.equal(own(text), null));
}
