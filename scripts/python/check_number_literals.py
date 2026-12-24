#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/check_number_literals.py
# Purpose: Report numbers typed by hand into the manuscript text (issue #517).
#
#          A result belongs in the text as \vclaim{<id>}: the number then comes
#          from the file that produced it and is re-checked at every compile. A
#          typed number has no source, and nothing notices when it is wrong.
#
#          Most typed numbers are not results (a software version, a protocol
#          constant, the name of a run). Two ways to say so:
#            * \noclaim{...} around the text, for a single place;
#            * number_literals.allow in ./config.yaml, for a kind of number:
#
#                number_literals:
#                  level: error
#                  claim_macros:              # own macros that print a claim
#                    - myval                  # no argument is checked
#                    - mymark: 1              # the first is a label; the rest is text
#                  allow:
#                    - kind: software versions
#                      patterns: ['Ubuntu~24\.04', 'CC BY 4\.0']
#                    - kind: protocol constants
#                      patterns: ['seed 3046']
#                      files: ['02_supplementary/contents/methods.tex']
#
#              Each entry names its kind; a number is allowed when a match of a
#              pattern covers it. Patterns see one line of the source as it is
#              written, except that claims, references and layout are blank.
#
#          What it cannot see: numbers written as words ("ten runs"), numbers in
#          CSV tables and in pictures, and whether an allowed number is right.
#
#          Severity off|warn|error, default off (opt-in). Precedence (highest ->
#          lowest), via the shared _severity resolver: --level, env
#          SCITEX_WRITER_NUMBER_LITERALS, project ./config.yaml
#          number_literals.level, user ~/.scitex/writer/config.yaml.
#
# Usage:
#   python check_number_literals.py [project_dir]
#                                   [--doc-type manuscript|supplementary|revision|all]
#                                   [--level off|warn|error]
#
# Self-contained: stdlib + optional PyYAML (config only) + sibling _severity.py.

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _severity import _load_config_data, resolve_level  # noqa: E402

GREEN = "\033[0;32m"
YELLOW = "\033[1;33m"
RED = "\033[0;31m"
DIM = "\033[0;90m"
BOLD = "\033[1m"
NC = "\033[0m"

_CHECK = "number_literals"
_ENV = "SCITEX_WRITER_NUMBER_LITERALS"
_LEVELS = ("off", "warn", "error")
_DOC_DIRS = {
    "manuscript": "01_manuscript",
    "supplementary": "02_supplementary",
    "revision": "03_revision",
}

# Not the author's text: styles, retired files, and what a compile writes.
_SKIP_DIRS = {"latex_styles", "legacy", "archive", "compiled"}
# Front matter (addresses, dates) and generated files.
_SKIP_FILES = {
    "authors.tex",
    "journal_name.tex",
    "keywords.tex",
    "wordcount.tex",
    "FINAL.tex",
}

# Macros whose arguments are not running text. The value is how many brace
# arguments to blank; None means all of them.
_SILENT = dict.fromkeys(
    """vclaim stxclaim noclaim label ref eqref autoref cref Cref pageref nameref
    hyperref cite citep citet citealp citealt citeauthor citeyear citeyearpar
    nocite input include includegraphics includepdf url path hypersetup
    pdfbookmark begin end si unit hspace vspace setlength addtolength setcounter
    addtocounter color definecolor rowcolor cellcolor columncolor
    bibliography bibliographystyle graphicspath fontsize selectfont texttt verb
    newcommand renewcommand providecommand DeclareRobustCommand cmidrule cline
    linespread rule raisebox resizebox scalebox usepackage documentclass""".split()
)
_SILENT.update(
    {"sclaim": 2, "href": 1, "textcolor": 1, "multicolumn": 2, "multirow": 2}
)

_SKIP_ENVS = (
    "equation|align|gather|multline|eqnarray|displaymath|verbatim|lstlisting"
    "|minted|noclaimblock|comment|tikzpicture"
)
_SKIP_ENV = re.compile(
    r"\\begin\{(" + _SKIP_ENVS + r")(\*?)\}.*?\\end\{\1\2\}", re.DOTALL
)
_COMMENT = re.compile(r"(?<!\\)((?:\\\\)*)%.*")
_MACRO = re.compile(r"\\([A-Za-z]+)\*?")
_LAYOUT = [
    re.compile(r"\\\\\*?\[[^\]\n]*\]"),  # \\[2pt]
    re.compile(r"\\\[.*?\\\]", re.DOTALL),  # display math \[...\]
    re.compile(r"(?<!\\)\$\$.*?\$\$", re.DOTALL),
]
# Digits that are part of a name, blanked only AFTER the allowed patterns were
# matched: an author writes a pattern against the text as it stands.
_LABELS = [
    re.compile(r"\\[A-Za-z]+"),  # \approx18: the macro ends where the digits start
    re.compile(r"[_^]\{[^{}]*\}|[_^]\d"),  # indices and exponents
    re.compile(r"[-+]?\d*\.?\d+(?:pt|em|ex|bp|sp)\b"),  # a bare TeX length
    # The number of a display item or of a review comment is its name.
    re.compile(
        r"\b(?:Figs?\.|Figures?|Tables?|Box(?:es)?|Sections?|Extended\s+Data|Reviewer|Comment)"
        r"(?:~|\s+|\\,|\\ )S?\d+[a-z]?\b"
    ),
]
# A word that starts with a letter and holds a digit is a name: E2-1, SHA-256,
# v2.44. A unit or factor glued to the END (18s, 1.47x) makes no name.
_NAME = re.compile(r"(?<![\w.])[A-Za-z]\w*(?:[-./]\w+)*")
_NUMBER = re.compile(
    r"(?<![\w.@#])\d+(?:(?:[.,]|\{,\})\d+)*(?:-\d+(?:\.\d+)*)*(?!D\b)(?!\d)"
)


def _blank(text, start, end):
    """``text`` with [start, end) replaced by spaces; line breaks stay."""
    return text[:start] + re.sub(r"[^\n]", " ", text[start:end]) + text[end:]


def _group_end(text, pos, opening, closing):
    """End of the balanced group that opens at ``pos``; None when unclosed."""
    depth, i = 0, pos
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == opening:
            depth += 1
        elif text[i] == closing:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return None


def _blank_macros(text, silent):
    """Blank the [options] of every macro and the arguments ``silent`` names."""
    pos = 0
    while True:
        macro = _MACRO.search(text, pos)
        if macro is None:
            return text
        name, end, groups = macro.group(1), macro.end(), 0
        limit = silent.get(name, 0)
        while end < len(text):
            if text[end] == "[":
                stop = _group_end(text, end, "[", "]")
            elif text[end] == "(" and name == "cmidrule":
                stop = _group_end(text, end, "(", ")")
            elif text[end] == "{" and (limit is None or groups < limit):
                stop = _group_end(text, end, "{", "}")
                groups += 1
            else:
                break
            if stop is None:
                break
            end = stop
        start = macro.start() if name in silent else macro.end()
        text = _blank(text, start, end)
        pos = end


def visible(text, claim_macros=()):
    """The running text of a .tex source; comments, claims, references and
    layout are blanked in place, so every character keeps its position."""
    text = _COMMENT.sub(
        lambda m: m.group(1) + " " * (len(m.group(0)) - len(m.group(1))), text
    )
    for env in reversed(list(_SKIP_ENV.finditer(text))):
        text = _blank(text, env.start(), env.end())
    text = _blank_all(text, _LAYOUT)
    return _blank_macros(text, {**_SILENT, **dict(claim_macros)})


def _blank_all(text, patterns):
    for pattern in patterns:
        for hit in reversed(list(pattern.finditer(text))):
            text = _blank(text, hit.start(), hit.end())
    return text


def _without_names(text):
    """``visible`` text without the digits that belong to a name or an index."""
    return _NAME.sub(
        lambda m: " " * len(m.group(0)) if re.search(r"\d", m.group(0)) else m.group(0),
        _blank_all(text, _LABELS),
    )


def typed_numbers(text, patterns=(), claim_macros=()):
    """``([(line number, number)], used)``: the numbers no pattern covers.

    ``patterns`` are compiled; ``used`` holds those that covered a number, so
    that stale ones can be named.
    """
    found, used = [], set()
    shown = visible(text, claim_macros)
    lines = zip(shown.split("\n"), _without_names(shown).split("\n"))
    for lineno, (line, bare) in enumerate(lines, 1):
        numbers = list(_NUMBER.finditer(bare))
        if not numbers:
            continue
        spans = [(p, m.span()) for p in patterns for m in p.finditer(line)]
        for number in numbers:
            covering = [
                p for p, (a, b) in spans if a <= number.start() and number.end() <= b
            ]
            if covering:
                used.update(covering)
            else:
                found.append((lineno, number.group(0)))
    return found, used


def read_settings(project_dir):
    """``(claim_macros, entries, problems)`` from number_literals in config.yaml.

    An entry is ``(kind, compiled patterns, files or None)``.
    """
    data = _load_config_data(Path(project_dir) / "config.yaml") or {}
    block = data.get(_CHECK)
    if not isinstance(block, dict):
        return {}, [], []
    entries, problems = [], []
    for i, raw in enumerate(block.get("allow") or [], 1):
        where = f"config.yaml: {_CHECK}.allow entry {i}"
        if not isinstance(raw, dict) or not raw.get("kind") or not raw.get("patterns"):
            problems.append(f"{where} needs a kind and patterns")
            continue
        try:
            compiled = [re.compile(p) for p in raw["patterns"]]
        except (re.error, TypeError) as exc:
            problems.append(f"{where} ({raw['kind']}): bad pattern: {exc}")
            continue
        entries.append((raw["kind"], compiled, raw.get("files")))
    macros = {}
    for raw in block.get("claim_macros") or []:
        pairs = raw.items() if isinstance(raw, dict) else [(raw, None)]
        for name, count in pairs:
            if isinstance(name, str) and (count is None or isinstance(count, int)):
                macros[name.lstrip("\\")] = count
            else:
                problems.append(f"config.yaml: {_CHECK}.claim_macros: bad entry {raw!r}")
    return macros, entries, problems


def source_files(project_dir, doc_type):
    """The author's .tex files of one document, sorted."""
    contents = Path(project_dir) / _DOC_DIRS[doc_type] / "contents"
    return [
        path
        for path in sorted(contents.rglob("*.tex"))
        if path.is_file()
        and path.name not in _SKIP_FILES
        and not _SKIP_DIRS & set(path.relative_to(contents).parts[:-1])
    ]


def main():
    parser = argparse.ArgumentParser(
        description="Report numbers typed by hand into the manuscript text: a "
        "result belongs in \\vclaim{<id>}."
    )
    parser.add_argument("project_dir", nargs="?", default=".")
    parser.add_argument("--doc-type", choices=[*_DOC_DIRS, "all"], default="all")
    parser.add_argument(
        "--level",
        choices=list(_LEVELS),
        default=None,
        help="Severity: off (default), warn or error. Overrides env and config.",
    )
    args = parser.parse_args()

    project_dir = Path(args.project_dir).resolve()
    level = resolve_level(_CHECK, args.level, project_dir, default="off", env_var=_ENV)
    print(f"\n{BOLD}=== Typed Numbers (level={level}) ==={NC}\n")
    if level == "off":
        print(
            f"  {BOLD}{YELLOW}[INFO]{NC} numbers typed into the text are NOT "
            f"checked (level=off); set {_CHECK}.level in config.yaml"
        )
        return _summary(0, 0, 0)

    tag = f"{RED}[FAIL]{NC}" if level == "error" else f"{YELLOW}[WARN]{NC}"
    claim_macros, entries, problems = read_settings(project_dir)
    # A broken setting would silently allow nothing or everything: always fail.
    for problem in problems:
        print(f"  {RED}[FAIL]{NC} {problem}")

    findings, files, used = 0, 0, set()
    for doc_type in _DOC_DIRS if args.doc_type == "all" else [args.doc_type]:
        for path in source_files(project_dir, doc_type):
            files += 1
            name = path.relative_to(project_dir).as_posix()
            patterns = [
                p for _, ps, only in entries if only is None or name in only for p in ps
            ]
            text = path.read_text(encoding="utf-8", errors="replace")
            found, hit = typed_numbers(text, patterns, claim_macros)
            used |= hit
            lines = text.split("\n")
            by_line = {}
            for lineno, number in found:
                by_line.setdefault(lineno, []).append(number)
            for lineno, numbers in by_line.items():
                findings += len(numbers)
                print(f"  {tag} {name}:{lineno}: {', '.join(numbers)}")
                print(f"    {DIM}{lines[lineno - 1].strip()[:110]}{NC}")

    if not files:  # nothing was read, so nothing was checked
        print(f"  {tag} no .tex source found under {project_dir}")
        return _summary(0, int(level == "warn"), len(problems) + int(level == "error"))

    # Only a scan of everything can tell that a pattern matches nothing.
    if args.doc_type == "all":
        for kind, compiled, _ in entries:
            for pattern in compiled:
                if pattern not in used:
                    print(
                        f"  [INFO] allowed pattern matches nothing any more "
                        f"({kind}): {pattern.pattern}"
                    )
    if findings:
        print(
            f"\n    fix: cite a result with \\vclaim{{<id>}}; put any other number "
            f"in \\noclaim{{...}} or add its kind to {_CHECK}.allow in config.yaml"
        )
    elif not problems:
        print(f"  {GREEN}[PASS]{NC} no typed number in {files} source file(s)")
    errors = len(problems) + (findings if level == "error" else 0)
    return _summary(
        int(not findings and not problems),
        findings if level == "warn" else 0,
        errors,
    )


def _summary(passed, warnings, errors):
    print(
        f"\n{BOLD}Summary:{NC} {GREEN}{passed} passed{NC}, "
        f"{YELLOW}{warnings} warnings{NC}, {RED}{errors} errors{NC}"
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
