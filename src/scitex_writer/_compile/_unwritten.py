#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_unwritten.py

r"""What nobody wrote stays out of the PDF.

A new paper starts from a template that holds sample text ("Replace this with
your methods."), and one sample sentence even declares something in the
author's name ("The authors declare that they have no competing interests.").
Printed, the paper says things its author never said. So a section is left out
of the compiled document while it is

* empty, or holds comments only, under one of the template's own headings; or
* equal to the text a template shipped, this release's or an earlier one's.

"Equal" is decided by the words alone: comments, PDF bookmarks, labels and
white space do not count. One changed word makes it the author's section, and
it is printed. An author who wants a sample sentence exactly as it stands
writes the comment ``%% keep`` below its heading.

The same holds for the template's example figures and tables: one is an example
while its caption is the template's and nobody gave it a picture or data.

The known template texts are in ``template_texts.json`` beside this file,
written by ``scripts/maintenance/collect_template_texts.py``.

Standard library only: the engine's scripts load this file by its path, under
whatever ``python3`` runs them (``scripts/python/_unwritten_rule.py``).
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Iterable, NamedTuple, Optional

__all__ = [
    "KEEP_LINE",
    "LeftOut",
    "example_figures",
    "example_tables",
    "fingerprint",
    "is_sample",
    "known_texts",
    "leave_out",
    "mask_comments",
    "sample_pieces",
    "uses_macro",
    "words",
]

#: The author's one explicit choice to print a sample text as it is.
KEEP_LINE = "%% keep"

TEMPLATE_TEXTS = Path(__file__).with_name("template_texts.json")

_COMMENT = re.compile(r"(?<!\\)((?:\\\\)*)(%[^\n]*)")
_KEEP = re.compile(r"(?mi)^[ \t]*%+[ \t]*keep[ \t]*$")
_BANNER = re.compile(r"(?m)^% File: (\S+)[ \t]*$")
_BANNER_LINE = re.compile(r"% (?:=+|File: \S+)\s*$")
_BEGIN_DOCUMENT = re.compile(r"(?m)^[ \t]*\\begin\{document\}")

_BOOKMARK = r"\\pdfbookmark\s*\[(\d)\]\s*\{[^{}]*\}\s*\{[^{}]*\}"
_ANY_BOOKMARK = re.compile(_BOOKMARK)
_LEAD = re.compile(rf"(?:{_BOOKMARK}\s*)+\Z")
#: Where a section ends: the next one, the references, the end matter.
_BOUNDARY = re.compile(
    r"\\(?:(?P<section>section)\*?(?=\s*[\[{])"
    r"|(?P<floats>def\s*\\scitexend(?:tables|figures))(?![A-Za-z])"
    r"|(?:bibliography|printbibliography|appendix)(?![A-Za-z])"
    r"|begin\s*\{(?:frontmatter|thebibliography)\}"
    r"|end\s*\{(?:frontmatter|document)\})"
)
_BLOCKS = {
    "abstract": "Abstract",
    "keyword": "Keywords",
    "highlights": "Highlights",
    "graphicalabstract": "Graphical Abstract",
}
_BLOCK = re.compile(
    rf"\\begin\s*\{{(?P<name>{'|'.join(_BLOCKS)})\}}"
    r"(?P<body>.*?)\\end\s*\{(?P=name)\}",
    re.DOTALL,
)
_JOURNAL = re.compile(r"\\journal\s*\{\s*Journal Name Here\s*\}")
_REFERENCES = re.compile(
    rf"(?:{_BOOKMARK}\s*)?\\bibliography\s*\{{[^{{}}]*\}}"
    r"|\\bibliographystyle\s*\{[^{}]*\}"
)
_SILENT = re.compile(
    rf"{_BOOKMARK}|\\label\s*\{{[^{{}}]*\}}|\\vspace\*?\s*\{{[^{{}}]*\}}"
    r"|\\(?:clearpage|newpage|noindent|par)(?![A-Za-z])"
)
_PAGE_BREAK = re.compile(r"\\(?:clearpage|newpage)(?![A-Za-z])")
_DEFINITION = re.compile(
    r"\\(?:(?:re)?newcommand|providecommand|DeclareRobustCommand"
    r"|(?:New|Renew|Provide|Declare)DocumentCommand|[gex]?def)"
    r"\*?\s*\{?\s*\\([A-Za-z@]+)"
)


class LeftOut(NamedTuple):
    """A section that is not printed: its heading, and the file it is in."""

    title: str
    file: str


def mask_comments(text: str) -> str:
    """``text`` with every comment blanked; offsets and lines stay the same."""
    return _COMMENT.sub(lambda m: m[1] + " " * len(m[2]), text)


def words(text: str) -> str:
    """The text that counts: no comments, bookmarks, labels or white space."""
    return " ".join(_SILENT.sub(" ", mask_comments(text)).split())


def fingerprint(title: str, text: str) -> str:
    """The name under which ``template_texts.json`` knows a piece of text."""
    return hashlib.sha256(f"{words(title)}\n{words(text)}".encode()).hexdigest()[:20]


_known: Optional[dict] = None


def known_texts() -> dict:
    """``{"titles": [...], "texts": {fingerprint: how it begins}}``."""
    global _known
    if _known is None:
        _known = json.loads(TEMPLATE_TEXTS.read_text(encoding="utf-8"))
    return _known


def is_sample(title: str, text: str) -> bool:
    """Whether ``text`` under ``title`` is a template's, word for word."""
    return fingerprint(title, text) in known_texts()["texts"]


def _sample_captions(media_dir: Path) -> list[str]:
    """Names (without ``.tex``) of the captions that are a template's."""
    names = []
    for caption in sorted(media_dir.glob("*.tex")):
        if not caption.is_file():
            continue
        try:
            text = caption.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if not _KEEP.search(text) and is_sample("caption", text):
            names.append(caption.stem)
    return names


def example_figures(media_dir: Path) -> set[str]:
    """The template's figures nobody touched, by name (``01_example_figure``).

    A file of the same name, or a panel of the same number (``01a_left.png``),
    is a picture somebody added.
    """
    others = {
        path.stem
        for path in Path(media_dir).glob("[0-9]*")
        if path.suffix != ".tex" and (path.is_file() or path.is_symlink())
    }
    examples = set()
    for name in _sample_captions(Path(media_dir)):
        number = name.split("_", 1)[0]
        own = re.compile(rf"{re.escape(name)}|{number}(?:[A-Za-z](?:_.*)?)?")
        if not any(own.fullmatch(other) for other in others):
            examples.add(name)
    return examples


def example_tables(media_dir: Path) -> set[str]:
    """The template's tables nobody touched, by name (``01_example_table``)."""
    examples = set()
    for name in _sample_captions(Path(media_dir)):
        files = [Path(media_dir) / f"{name}{end}" for end in (".csv", ".xlsx", ".xls")]
        data = [file for file in files if file.is_file()]
        try:
            texts = [file.read_text(encoding="utf-8") for file in data]
        except (OSError, UnicodeDecodeError):
            continue
        if all(is_sample("csv", text) for text in texts):
            examples.add(name)
    return examples


class _Piece(NamedTuple):
    title: str
    body: str
    start: int
    end: int
    kept: bool


def _group_end(masked: str, opening: int) -> int:
    """Index after the ``}`` closing the ``{`` at ``opening`` (-1: none)."""
    depth = 0
    for match in re.compile(r"\\.|[{}]", re.DOTALL).finditer(masked, opening):
        if match[0] == "{":
            depth += 1
        elif match[0] == "}":
            depth -= 1
            if depth == 0:
                return match.end()
    return -1


def _lead_start(text: str, masked: str, at: int) -> int:
    """Where a heading begins, with its bookmarks and the comments right above."""
    lead = _LEAD.search(masked, 0, at)
    start = lead.start() if lead else at
    while True:
        line = text.rfind("\n", 0, start) + 1
        if text[line:start].strip() or line == 0:
            return start
        above = text.rfind("\n", 0, line - 1) + 1
        comment = text[above:line].lstrip()
        if not comment.startswith("%") or _BANNER_LINE.match(comment):
            return line
        start = above


def _sections(text: str, masked: str, begin: int) -> Iterable[_Piece]:
    """Every top-level ``\\section`` of the body, up to where the next begins."""
    marks = []  # (start with its lead, end of the command, title or None)
    depth, seen, skip = 0, begin, begin
    for match in _BOUNDARY.finditer(masked, begin):
        if match.start() < skip:
            continue
        between = re.sub(r"\\.", "", masked[seen : match.start()], flags=re.DOTALL)
        depth += between.count("{") - between.count("}")
        seen = match.start()
        if depth != 0:
            continue
        if match["floats"]:
            # The definition holds a \section of its own: step over it.
            skip = _group_end(masked, masked.find("{", match.end()))
            if skip < 0:
                return
            seen = skip
            marks.append((match.start(), skip, None))
        elif match["section"]:
            opening = masked.find("{", match.end())
            end = _group_end(masked, opening) if opening >= 0 else -1
            if end < 0:
                return
            title = masked[opening + 1 : end - 1]
            marks.append((_lead_start(text, masked, match.start()), end, title))
        else:
            marks.append((_lead_start(text, masked, match.start()), match.end(), None))
    for (start, end, title), following in zip(marks, marks[1:]):
        if title is not None:
            body = slice(end, max(end, following[0]))
            kept = bool(_KEEP.search(text[start : body.stop]))
            yield _Piece(title, masked[body], start, body.stop, kept)


def _blocks(text: str, masked: str, begin: int) -> Iterable[_Piece]:
    """The abstract, the keywords, the highlights."""
    for match in _BLOCK.finditer(masked, begin):
        kept = bool(_KEEP.search(text[match.start() : match.end()]))
        yield _Piece(
            _BLOCKS[match["name"]], match["body"], match.start(), match.end(), kept
        )


def _unwritten(piece: _Piece) -> bool:
    if piece.kept:
        return False
    if words(piece.body):
        return is_sample(piece.title, piece.body)
    return words(piece.title) in known_texts()["titles"]


def _blank(text: str, note: str, kept: str = "") -> str:
    """Comment lines in place of ``text``: the document keeps its line numbers.

    Page breaks stay, and so does ``kept``.
    """
    lines = text.count("\n")
    breaks = "".join(m[0] for m in _PAGE_BREAK.finditer(mask_comments(text)))
    breaks = kept + breaks + ("{}" if breaks else "")
    if lines <= 1 and breaks or lines == 0:
        return breaks + "\n" * lines
    rest = ["%"] * (lines - 1)
    if rest:
        rest[-1] = breaks
    return "\n".join([f"% {note}", *rest]) + "\n"


def _parent_bookmark(pieces: list[_Piece], index: int, text: str) -> str:
    """The outline entry above a left-out section, if printed ones are below it.

    "Ethics Declarations" comes first under "Additional Information" and
    carries that entry; the sections after it belong there too.
    """
    levels = [
        [(m[0], m[1]) for m in _ANY_BOOKMARK.finditer(text[p.start : p.end])]
        for p in pieces[index:]
    ]
    if len(levels[0]) < 2 or levels[0][0][1] >= levels[0][1][1]:
        return ""
    parent, level = levels[0][0]
    for piece, own in zip(pieces[index + 1 :], levels[1:]):
        if not own or own[0][1] <= level:
            return ""
        if not _unwritten(piece):
            return parent
    return ""


def _file_of(text: str, at: int) -> str:
    """The file a place of the flattened document came from."""
    found = ""
    for banner in _BANNER.finditer(text, 0, at):
        found = banner[1]
    return found.removeprefix("./")


def _body_start(text: str) -> int:
    match = _BEGIN_DOCUMENT.search(text)
    return match.end() if match else 0


def uses_macro(text: str, names: Iterable[str], also: str = "") -> bool:
    """Whether the document's body calls one of the macros ``names``.

    A macro defined with one of them counts too (``\\newcommand{\\auc}{\\vclaim
    {auc}}``). ``also`` is text the document reads while it is typeset.
    """
    masked = mask_comments(text)
    begin = _body_start(text)
    marks = list(_DEFINITION.finditer(masked))
    ends = [m.start() for m in marks[1:]] + [len(masked)]
    defined = [
        (m[1], masked[m.end() : min(end, m.end() + 2000)])
        for m, end in zip(marks, ends)
    ]
    found = set(names)
    while True:
        call = re.compile(rf"\\(?:{'|'.join(map(re.escape, found))})(?![A-Za-z@])")
        more = {name for name, meaning in defined if call.search(meaning)} - found
        if not more:
            break
        found |= more
    return bool(call.search(masked, begin) or call.search(mask_comments(also)))


def sample_pieces(text: str) -> list[tuple[str, str]]:
    """``(title, text)`` of every section and block of a template file."""
    begin, masked = _body_start(text), mask_comments(text)
    pieces = [*_blocks(text, masked, begin)]
    ended = text + "\n\\end{document}\n"
    pieces += _sections(ended, mask_comments(ended), begin)
    return [(words(p.title), words(p.body)) for p in pieces]


def leave_out(text: str, also: str = "") -> tuple[str, list[LeftOut]]:
    """The flattened document without what nobody wrote, and what that was.

    Line numbers do not change. With no citation left, the reference list goes
    too: LaTeX has nothing to put into it, and reports an error instead.
    ``also`` is text the document reads while it is typeset.
    """
    begin, masked = _body_start(text), mask_comments(text)
    left_out, blanks = [], []
    for pieces in (
        [*_blocks(text, masked, begin)],
        [*_sections(text, masked, begin)],
    ):
        for index, piece in enumerate(pieces):
            if not _unwritten(piece):
                continue
            title = words(piece.title)
            left_out.append((piece.start, title, _file_of(text, piece.start)))
            note = f"Left out, nobody wrote it yet: {title}"
            parent = _parent_bookmark(pieces, index, masked)
            blank = _blank(text[piece.start : piece.end], note, parent)
            blanks.append((piece.start, piece.end, blank))
    for start, end, blank in sorted(blanks, reverse=True):
        text = text[:start] + blank + text[end:]

    masked = mask_comments(text)
    for match in reversed([*_JOURNAL.finditer(masked)]):
        text = text[: match.start()] + r"\journal{\relax}" + text[match.end() :]

    if not uses_macro(text, _CITING, also):
        masked = mask_comments(text)
        for match in reversed([*_REFERENCES.finditer(masked, _body_start(text))]):
            blank = "\n" * match[0].count("\n")
            text = text[: match.start()] + blank + text[match.end() :]
    # A heading may be there twice, first in base.tex and then in its own file;
    # the headings above the figures and tables are not the author's to write.
    named = {title: file for _, title, file in sorted(left_out)}
    return text, [
        LeftOut(title, named.pop(title))
        for _, title, _ in sorted(left_out)
        if title in named and title not in ("Figures", "Tables")
    ]


#: The macros that cite (natbib and biblatex names, and the writer's own).
_CITING = (
    "cite citep citet citealp citealt citeauthor citeyear citeyearpar citenum "
    "citetext Cite Citep Citet Citealp Citealt Citeauthor citefullauthor nocite "
    "parencite textcite autocite footcite supercite fullcite clewcite"
).split()

# EOF
