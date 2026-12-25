#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/_paper_sections.py

r"""Which file of the writer each ``\section`` of a paper goes into.

The writer prints its files in one fixed order. The order of the paper counts
more than the names of the files: a section that would jump over an earlier
one stays behind that one, in the same file. So "Introduction, Results,
Discussion, Methods" is printed in that order, with the methods in the file
of the discussion. Only statements that belong after the references
(acknowledgments, funding, data availability) move there.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ._tex_scan import commands, cut, mask, plain

__all__ = [
    "ALL_SECTIONS",
    "BODY_SECTIONS",
    "Sections",
    "is_known_heading",
    "running_text",
    "split_sections",
]

#: The files of the running text, in the order they are printed.
BODY_SECTIONS = ("introduction", "methods", "results", "discussion")
ALL_SECTIONS = (*BODY_SECTIONS, "data_availability", "additional_info")

_BODY_HEADINGS = {
    "introduction": r"\bintroduction\b|^background\b|^motivation\b"
    r"|緒言|はじめに|序論|^序$|^背景|まえがき",
    "methods": (
        r"\bmethods?\b|\bmethodology\b|^materials\b|^procedures?\b"
        r"|\bexperimental (?:setup|design|procedures?|section)\b"
        r"|方法|手法|材料"
    ),
    "results": r"\bresults?\b|^findings\b|結果|^成績",
    "discussion": r"\bdiscussion\b|\bconclusions?\b|^concluding\b|^outlook\b"
    r"|考察|結論|結語|おわりに|まとめ",
}
_BACK_HEADINGS = {
    "data_availability": (
        r"\b(?:data|code|materials?|software)\b.*\bavailability\b"
        r"|\bavailability of\b|データ.*(?:公開|利用|入手)"
    ),
    "additional_info": (
        r"^acknowledge?ments?\b|^funding\b|^financial\b|\bauthors?.* contributions?\b"
        r"|\bcontributions? of (?:the )?authors?\b|\bcompeting\b"
        r"|\bconflicts? of interests?\b|^declarations?\b|^ethic"
        r"|謝辞|利益相反|^資金|研究費|助成|著者.*(?:貢献|役割)|^倫理"
    ),
}
_PAGE_BREAK = re.compile(r"\\(?:clearpage|newpage|cleardoublepage)(?![A-Za-z@])")


@dataclass
class Sections:
    """``texts``: file -> TeX. ``placed``: headings that need a word."""

    texts: dict = field(default_factory=dict)
    #: ``(heading, file)`` where the file's name does not say what is in it.
    placed: list = field(default_factory=list)
    #: Every heading, by file.
    headings: dict = field(default_factory=dict)

    def add(self, name: str, text: str) -> None:
        if text.strip():
            before = self.texts.get(name)
            self.texts[name] = f"{before}\n\n{text.strip()}" if before else text.strip()


def _kind(heading: str) -> str:
    """The file a heading names, or ``""``."""
    lowered = heading.lower()
    for name, pattern in _BACK_HEADINGS.items():
        if re.search(pattern, lowered):
            return name
    found = [
        (match.start(), name)
        for name, pattern in _BODY_HEADINGS.items()
        if (match := re.search(pattern, lowered))
    ]
    return min(found)[1] if found else ""


def is_known_heading(heading: str) -> bool:
    """Whether a file of the writer is named by ``heading`` and nothing else."""
    return len(heading.split()) <= 6 and bool(_kind(heading))


def _top_level(masked: str, found: list) -> list:
    """The commands of ``found`` that do not stand inside braces."""
    kept, depth, at = [], 0, 0
    for command in found:
        between = re.sub(r"\\.", "", masked[at : command.start], flags=re.DOTALL)
        depth += between.count("{") - between.count("}")
        at = command.start
        if depth <= 0:
            kept.append(command)
    return kept


def split_sections(text: str) -> Sections:
    r"""Put every top-level ``\section`` of the body ``text`` into a file."""
    result, masked = Sections(), mask(text)
    marks = _top_level(masked, list(commands(masked, ["section"])))
    lead = text[: marks[0].start] if marks else text
    # A page break behind the title page has nothing to divide any more.
    result.add("introduction", _PAGE_BREAK.sub("", lead) if marks else lead)
    furthest, last = 0, "introduction"
    ends = [mark.start for mark in marks[1:]] + [len(text)]
    for mark, end in zip(marks, ends):
        heading = plain(text[slice(*mark.argument)])
        kind = _kind(heading)
        if kind in _BACK_HEADINGS:
            name = kind
        elif kind and BODY_SECTIONS.index(kind) >= furthest:
            furthest = BODY_SECTIONS.index(kind)
            name = kind
        elif kind:
            name = BODY_SECTIONS[furthest]
        else:
            name = last
        last = name
        if name != kind:
            result.placed.append((heading, name))
        result.headings.setdefault(name, []).append(heading)
        result.add(name, text[mark.start : end])
    return result


#: The writer does these itself, or lays the page out without them.
_DROPPED = re.compile(
    r"\\(?:maketitle|tableofcontents|listoffigures|listoftables|linenumbers"
    r"|IEEEpeerreviewmaketitle|IEEEdisplaynontitleabstractindextext|printbibliography"
    r"|doublespacing|onehalfspacing|singlespacing|onecolumn|twocolumn)(?![A-Za-z@])"
    r"(?:[ \t]*\[[^\]]*\])?"
    r"|\\(?:begin|end)\s*\{(?:frontmatter|titlepage)\}"
)
_DROPPED_WITH_ARGUMENT = (
    "title subtitle date thispagestyle pagestyle pagenumbering bibliography "
    "bibliographystyle journal markboth titlerunning authorrunning "
    "addbibresource".split()
)


def running_text(body: str, masked: str, also: list) -> str:
    """``body`` without what the writer prints from other files, or itself.

    ``also`` are further spans to leave out (abstract, keywords, authors).
    """
    spans = [*also]
    spans += [(c.start, c.end) for c in commands(masked, _DROPPED_WITH_ARGUMENT)]
    spans += [match.span() for match in _DROPPED.finditer(masked)]
    return re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", cut(body, spans)).strip()


# EOF
