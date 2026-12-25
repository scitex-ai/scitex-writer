#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/_paper.py

r"""Read a finished LaTeX paper: what is its title, its methods, its pictures.

:func:`read_paper` reads a folder (an unpacked ZIP) and returns a
:class:`Paper`: the contents of the writer's files, the files that come along,
and a :class:`Note` for everything of the paper that does not. Nothing is run
and nothing is written here.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Optional

from ._paper_authors import AUTHOR_COMMANDS, Authors, read_authors
from ._paper_preamble import Preamble, read_preamble, style_reader
from ._paper_sections import Sections, running_text, split_sections
from ._parsing import detect_main_tex, read_tex
from ._tex_scan import commands, cut, environments, mask, plain
from ._zip_files import ZipRefused

__all__ = ["MAX_TEXT", "NOTES", "PICTURES", "Note", "Paper", "listed", "read_paper"]

#: Characters of LaTeX, all \\input files together. A book has about a million.
MAX_TEXT = 3_000_000
_MAX_DEPTH = 10

PICTURES = (".pdf", ".png", ".jpg", ".jpeg")
#: Pictures the PDF engine cannot print.
UNPRINTABLE = (".eps", ".ps", ".svg", ".tif", ".tiff", ".gif", ".bmp", ".webp")
_DATA = (".csv", ".tsv")

#: Code -> what the person reads. The page has the same codes in Japanese.
NOTES = {
    "layout": (
        "The page layout is the one of SciTeX Writer, not the one of your paper "
        "({names})."
    ),
    "reference_style": (
        "References are numbered in the order they appear. Your paper used the "
        "style {names}."
    ),
    "section_placed": "The section \"{names}\" is in the file {place}.",
    "left_out": "Settings of your paper that are not used: {names}.",
    "input_missing": "Your paper reads files that did not come with it: {names}.",
    "picture_missing": "Pictures that did not come with your paper: {names}.",
    "picture_format": (
        "Pictures that cannot be printed in this format: {names}. "
        "Save them as PDF or PNG."
    ),
    "bib_missing": "Reference files that did not come with your paper: {names}.",
    "references_written": (
        "The references written in the text are now in the file {names}."
    ),
    "title_missing": "No title was found. The title of your project stays.",
    "authors_missing": "No authors were found. The authors of your project stay.",
    "abstract_missing": "No abstract was found. The abstract is empty now.",
    "title_note": "The note at the title was left out: {names}.",
    "title_first_line": "The first line was taken as the title. Please check it.",
    "authors_check": "Taken as the authors: {names}. Please check them.",
    "layout_word": (
        "The page layout is the one of SciTeX Writer, not the one of your Word file."
    ),
    "references_not_cited": (
        "References that no number in the text points to: {names}. They are printed "
        "in the list."
    ),
    "citations_check": (
        "These numbers are now citations. Please check that each one is a citation "
        "and not a result: {names}."
    ),
    "brackets_kept": (
        "These numbers in brackets stay as they were typed: {names}. Cite the "
        "reference yourself where one is a citation."
    ),
    "word_drawings": "Drawings or charts made in Word that were left out: {names}.",
    "word_pictures": "Pictures that could not be taken over: {names}.",
    "word_equations": "Equations that need a check, some signs may be missing: {names}.",
    "word_symbols": "Signs of a special symbol font that were left out: {names}.",
    "word_tables": "Tables inside tables that were left out: {names}.",
    "word_text_boxes": "Text boxes, now ordinary text: {names}.",
    "word_changes": "Tracked changes, taken as accepted: {names}.",
    "word_comments": "The comments of the Word file were left out.",
    "other_papers": "Other documents in the ZIP were not brought in: {names}.",
}


@dataclass(frozen=True)
class Note:
    """Something the author should know; ``code`` is a key of :data:`NOTES`."""

    code: str
    names: str = ""
    place: str = ""

    def __str__(self) -> str:
        return NOTES[self.code].format(names=self.names, place=self.place)


@dataclass
class Paper:
    """A paper, in the parts the writer keeps in files of their own."""

    main: str
    title: str = ""
    authors: Authors = field(default_factory=Authors)
    keywords: list = field(default_factory=list)
    abstract: str = ""
    sections: Sections = field(default_factory=Sections)
    preamble: Preamble = field(default_factory=Preamble)
    #: File name -> text, for the bibliography folder.
    bibliographies: dict = field(default_factory=dict)
    #: Path in the ZIP -> the file: pictures and tables of data.
    files: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)


def listed(names) -> str:
    """Up to eight names in a sentence."""
    names = list(dict.fromkeys(names))
    more = f" (+{len(names) - 8})" if len(names) > 8 else ""
    return ", ".join(names[:8]) + more


class _Folder:
    """The files of the ZIP, by the path the paper gives them."""

    def __init__(self, root: Path, main: Path, beside: Optional[Path] = None):
        self.root, self.beside = root, beside
        self.base = main.parent
        self.graphics = ["."]

    def name(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def find(self, written: str, endings=("",), folders=(".",)) -> Optional[Path]:
        """The file ``written`` means; never one outside the ZIP."""
        if not written or "\x00" in written or os.path.isabs(written):
            return None
        for base in dict.fromkeys((self.base, self.root)):
            for folder in folders:
                for ending in endings:
                    path = Path(os.path.normpath(base / folder / (written + ending)))
                    if path.is_relative_to(self.root) and path.is_file():
                        return path
        return None

    def is_beside(self, written: str, endings=("",)) -> bool:
        """Whether the project already has the file ``written``."""
        if self.beside is None or "\x00" in written or os.path.isabs(written):
            return False
        for ending in endings:
            path = Path(os.path.normpath(self.beside / (written + ending)))
            if path.is_relative_to(self.beside) and path.is_file():
                return True
        return False


class _Text:
    r"""The main file with every ``\input`` put in its place."""

    def __init__(self, folder: _Folder):
        self.folder, self.left, self.missing = folder, MAX_TEXT, []
        self.used: set = set()

    def read(self, path: Path, depth: int = 0) -> str:
        text = read_tex(path).replace("\r\n", "\n").replace("\r", "\n")
        self.left -= len(text)
        if self.left < 0:
            raise ZipRefused("text_too_large")
        self.used.add(path)
        masked, pieces, at = mask(text), [], 0
        for found in commands(masked, ("input", "include", "subfile")):
            written = masked[slice(*found.argument)].strip()
            if "\\" in written or "#" in written or found.start < at:
                continue
            inner = self.folder.find(written, (".tex", ""))
            if inner is None or depth >= _MAX_DEPTH:
                self.missing.append(written)
                inside = ""
            else:
                inside = _body_of(self.read(inner, depth + 1))[1]
            pieces += [text[at : found.start], inside]
            at = found.end
        return "".join(pieces) + text[at:]


def _body_of(text: str) -> tuple:
    r"""``(preamble, body)``; a text without ``\begin{document}`` is a body."""
    document = next(environments(mask(text), ["document"]), None)
    if document is None:
        return "", text
    return text[: document.start], text[slice(*document.argument)]


def _document_class(preamble: str) -> str:
    masked = mask(preamble)
    found = next(commands(masked, ["documentclass"]), None)
    return masked[slice(*found.argument)].strip() if found else ""


def _without(text: str, names) -> tuple:
    r"""``(text without \name{...}, what stood in the braces)``."""
    found = list(commands(mask(text), names))
    inside = [text[slice(*command.argument)] for command in found]
    return cut(text, [(c.start, c.end) for c in found]), inside


def _read_title(text: str, paper: Paper) -> None:
    found = [text[slice(*c.argument)] for c in commands(mask(text), ["title"])]
    if not found:
        paper.notes.append(Note("title_missing"))
        return
    title, thanks = _without(found[-1], ["thanks", "footnote", "tnoteref"])
    if thanks:
        paper.notes.append(Note("title_note", listed(map(plain, thanks))))
    title = re.sub(r"\\\\\*?(?:\[[^\]]*\])?", " ", mask(title))
    paper.title = " ".join(title.split())


_KEYWORD_ENDS = re.compile(r"\\(?:sep|and|PACS|MSC)(?![A-Za-z])|\\\\|[,;\n]|\$\\cdot\$")


def _read_keywords(body: str, masked: str, paper: Paper) -> list:
    found = [
        *environments(masked, ("keyword", "keywords", "IEEEkeywords")),
        *commands(masked, ["keywords"]),
    ]
    for one in found:
        inside = masked[slice(*one.argument)]
        words = (" ".join(word.split()).strip(" .") for word in _KEYWORD_ENDS.split(inside))
        paper.keywords += [word for word in words if word]
    return [(one.start, one.end) for one in found]


def _read_abstract(body: str, masked: str, paper: Paper) -> list:
    found = [*environments(masked, ["abstract"]), *commands(masked, ["abstract"])]
    if not found:
        marks = list(commands(masked, ["section"]))
        for mark, after in zip(marks, [*marks[1:], None]):
            if plain(body[slice(*mark.argument)]).lower() in ("abstract", "summary"):
                end = after.start if after else len(body)
                found = [mark._replace(argument=(mark.end, end), end=end)]
                break
    if not found:
        paper.notes.append(Note("abstract_missing"))
        return []
    paper.abstract = body[slice(*found[0].argument)].strip()
    return [(found[0].start, found[0].end)]


def _written_references(body: str, masked: str) -> tuple:
    r"""``(BibTeX of \begin{thebibliography}, spans)``.

    Every reference becomes an entry that prints the text as it was written.
    """
    found = list(environments(masked, ["thebibliography"]))
    entries, spans = [], []
    for one in found:
        inside = body[slice(*one.argument)]
        marks = list(commands(mask(inside), ["bibitem"]))
        written = []
        for mark, end in zip(marks, [m.start for m in marks[1:]] + [len(inside)]):
            key = inside[slice(*mark.argument)].strip()
            text = mask(inside[mark.end : end]).replace(r"\newblock", " ")
            text = " ".join(text.split())
            depth = re.sub(r"\\.", "", text)
            if not re.fullmatch(r"[^\s,{}%#\"\\]+", key) or (
                depth.count("{") != depth.count("}")
            ):
                break
            written.append(f"@misc{{{key},\n  note = {{{text}}}\n}}")
        else:
            entries += written
            spans.append((one.start, one.end))
    return "\n\n".join(entries), spans


_NAMES = re.compile(r"\{([^{}\\]+)\}")


def _distinct_keys(keys: list) -> dict:
    """Old -> new name for the keys that begin with the same three letters.

    natbib tells entries without author and year apart by these letters, and
    prints a stray "." in front of the text of those that share them.
    """
    starts = [key[:3].lower() for key in keys]
    return {
        key: f"{number:03d}-{key}"
        for number, key in enumerate(keys, 1)
        if starts.count(key[:3].lower()) > 1
    }


def _renamed(text: str, names: dict, known: set) -> str:
    r"""``text`` with the new names in every ``{..}`` that lists only keys.

    Not in ``\cite`` alone: a paper may cite with a command of its own.
    """

    def new(match: re.Match) -> str:
        keys = [key.strip() for key in match[1].split(",")]
        if not set(keys) <= known:
            return match[0]
        return "{" + ",".join(names.get(key, key) for key in keys) + "}"

    return _NAMES.sub(new, text) if names else text


def _read_bibliographies(text: str, folder: _Folder, paper: Paper) -> None:
    masked, wanted = mask(text), []
    for one in commands(masked, ("bibliography", "addbibresource")):
        wanted += [n.strip() for n in masked[slice(*one.argument)].split(",")]
    missing, found = [], []
    for written in filter(None, dict.fromkeys(wanted)):
        path = folder.find(written, (".bib", ""))
        if path is None:
            if not folder.is_beside(written, (".bib", "")):
                missing.append(written)
        else:
            found.append(path)
    for path in dict.fromkeys(found):
        name, number = f"{path.stem}.bib", 1
        while name in paper.bibliographies:
            number += 1
            name = f"{path.stem}_{number}.bib"
        paper.bibliographies[name] = read_tex(path)
    if missing:
        paper.notes.append(Note("bib_missing", listed(missing)))


def _graphics_folders(preamble: str) -> list:
    masked = mask(preamble)
    folders = ["."]
    for one in commands(masked, ["graphicspath"]):
        folders += re.findall(r"\{([^{}]*)\}", masked[slice(*one.argument)])
    return folders


def _with_found_pictures(text: str, folder: _Folder, seen: dict) -> str:
    """``text`` with every picture named by its path in the project.

    ``seen`` collects ``missing``, ``unprintable`` and ``used``.
    """
    masked, pieces, at = mask(text), [], 0
    for one in commands(masked, ("includegraphics", "includepdf")):
        written = masked[slice(*one.argument)].strip().strip('"')
        if "\\" in written or "#" in written:
            continue
        path = folder.find(written, ("", *PICTURES), folder.graphics)
        if path is None and folder.is_beside(written, ("", *PICTURES)):
            continue
        if path is None:
            other = folder.find(written, UNPRINTABLE, folder.graphics)
            seen["unprintable" if other else "missing"].append(written)
            continue
        if path.suffix.lower() in UNPRINTABLE:
            seen["unprintable"].append(written)
            continue
        name = folder.name(path)
        seen["used"].add(name)
        # A name without its ending stays so: LaTeX finds the same file.
        if name not in (written, *(written + ending for ending in PICTURES)):
            pieces += [text[at : one.argument[0]], name]
            at = one.argument[1]
    return "".join(pieces) + text[at:]


def _files_along(folder: _Folder, main: Path, used: set) -> dict:
    """Pictures and data of the ZIP: path in the project -> file."""
    found = {}
    for top, folders, names in os.walk(folder.root):
        folders[:] = sorted(f for f in folders if not f.startswith("."))
        for name in sorted(names):
            path = Path(top) / name
            ending = path.suffix.lower()
            if name.startswith(".") or ending not in (*PICTURES, *UNPRINTABLE, *_DATA):
                continue
            relative = folder.name(path)
            # The PDF of the paper itself is no picture of it.
            if path == main.with_suffix(".pdf") and relative not in used:
                continue
            found[relative] = path
    return found


def _other_papers(folder: _Folder, used: set) -> list:
    others = []
    for path in sorted(folder.root.rglob("*.tex")):
        if path not in used and _document_class(read_tex(path)):
            others.append(folder.name(path))
    return others


def read_paper(root: Path, beside: Optional[Path] = None) -> Paper:
    """Read the paper in the folder ``root``. Raises :class:`ZipRefused`.

    ``beside`` is the project it goes into: what lies there is not missing.
    """
    root = Path(root).resolve()
    main = detect_main_tex(root)
    if main is None:
        raise ZipRefused("no_paper")
    folder = _Folder(root, main, beside)
    text = _Text(folder)
    whole = text.read(main)
    head, body = _body_of(whole)
    kind = _document_class(head)
    folder.graphics = _graphics_folders(head)
    paper = Paper(main=PurePosixPath(folder.name(main)).as_posix())
    paper.notes.append(Note("layout", kind or "?"))

    _read_title(whole, paper)
    paper.authors = read_authors(whole, kind)
    if not paper.authors.tex:
        paper.notes.append(Note("authors_missing"))
    paper.preamble = read_preamble(head, style_reader(folder.base, read_tex))
    _read_bibliographies(whole, folder, paper)

    masked = mask(body)
    spans = _read_abstract(body, masked, paper)
    if not paper.abstract and (inside := _without(head, ["abstract"])[1]):
        paper.abstract = inside[0].strip()
        paper.notes = [n for n in paper.notes if n.code != "abstract_missing"]
    spans += _read_keywords(body, masked, paper)
    if not paper.keywords:
        _read_keywords(head, mask(head), paper)
    references, written = _written_references(body, masked)
    if references:
        name = "references_of_the_paper.bib"
        keys = re.findall(r"^@misc\{([^,]+),$", references, re.M)
        names = _distinct_keys(keys)
        for old, new in names.items():
            references = references.replace(f"@misc{{{old},\n", f"@misc{{{new},\n")
        paper.bibliographies[name] = references + "\n"
        paper.notes.append(Note("references_written", name))
        spans += written
    spans += [(c.start, c.end) for c in commands(masked, AUTHOR_COMMANDS)]

    seen: dict = {"missing": [], "unprintable": [], "used": set()}
    running = _with_found_pictures(running_text(body, masked, spans), folder, seen)
    paper.abstract = _with_found_pictures(paper.abstract, folder, seen)
    if references:
        running = _renamed(running, names, set(keys))
        paper.abstract = _renamed(paper.abstract, names, set(keys))
    paper.sections = split_sections(running)
    paper.files = _files_along(folder, main, seen["used"])

    styles = [
        masked[slice(*c.argument)].strip()
        for part in (head, body)
        for masked in [mask(part)]
        for c in commands(masked, ["bibliographystyle"])
    ]
    notes = [
        ("reference_style", [s for s in styles if s != "unsrtnat"]),
        ("left_out", paper.preamble.left_out),
        ("input_missing", text.missing),
        ("picture_missing", seen["missing"]),
        ("picture_format", seen["unprintable"]),
        ("other_papers", _other_papers(folder, text.used)),
    ]
    paper.notes += [Note(code, listed(names)) for code, names in notes if names]
    paper.notes += [
        Note("section_placed", heading, f"{name}.tex")
        for heading, name in paper.sections.placed
    ]
    return paper


# EOF
