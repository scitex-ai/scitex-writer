#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_sentence_claims.py

r"""``\sclaim``: a sentence claim and the evidence it rests on.

A conclusion sentence is an inference, not a number read from a file. It is
registered as a Clew *text* claim whose ``supports`` are what it rests on:
value, statistic, figure and table claims (their ids), citations
(``cite:<key>``) and, for a methods sentence, code or config files
(``file:<path>``). Clew verifies the claim through them (scitex-clew >= 0.56).

In LaTeX::

    \sclaim{<id>}{<id1>,<id2>,...}{<sentence text>}

prints the sentence unchanged. Its supports are the listed entries plus,
added automatically,

* every value claim written inside the text (``\vclaim{x}``, ``\clewval{x}``),
* every citation inside the text (``\cite{k}``, ``\citep{a,b}``, ...) as
  ``cite:<k>``,

in that order, without duplicates. This module is pure (no store access): it
finds the ``\sclaim`` calls of a project and works out their supports.
Registration is :func:`sentence_claim_specs` + ``add_claims``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from ._claim_locate import _TEX_DIRS

#: Prefix of a citation support (scitex-clew ``supports`` contract).
CITE_PREFIX = "cite:"
#: Prefix of a code or config file support.
FILE_PREFIX = "file:"
#: ``metadata.origin`` of a claim registered from an ``\sclaim`` call, so the
#: claims a manuscript no longer contains can be withdrawn (and only those).
SCLAIM_ORIGIN = "sclaim"

_SCLAIM = re.compile(r"\\sclaim(?![A-Za-z@])")
_VALUE_CLAIM = re.compile(r"\\(?:vclaim(?:\[[^\]]*\])?|clewval)\s*\{([^{}]*)\}")
_CITE = re.compile(
    r"\\(?:cite[A-Za-z]*|clewcite)\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^{}]*)\}"
)


@dataclass
class SentenceClaim:
    r"""One ``\sclaim`` call."""

    claim_id: str
    text: str
    file: Path
    line: int
    #: Entries written in the second argument, in order.
    listed: List[str] = field(default_factory=list)
    #: Entries found in the text (value claims, then ``cite:`` keys).
    automatic: List[str] = field(default_factory=list)

    @property
    def supports(self) -> List[str]:
        """Listed entries, then the automatic ones, each once."""
        return list(dict.fromkeys(self.listed + self.automatic))


def strip_comments(text: str) -> str:
    """``text`` with every TeX comment removed (line breaks kept)."""
    return "\n".join(_strip_line(line) for line in text.split("\n"))


def _strip_line(line: str) -> str:
    backslashes = 0
    for i, ch in enumerate(line):
        if ch == "%" and backslashes % 2 == 0:
            return line[:i]
        backslashes = backslashes + 1 if ch == "\\" else 0
    return line


def _group(text: str, start: int) -> Optional[Tuple[str, int]]:
    """The balanced ``{...}`` group at ``start`` (after spaces): (body, end)."""
    i = start
    while i < len(text) and text[i] in " \t\n":
        i += 1
    if i >= len(text) or text[i] != "{":
        return None
    depth, j = 0, i
    while j < len(text):
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[i + 1 : j], j + 1
        j += 1
    return None


def split_entries(listed: str) -> List[str]:
    """The comma-separated support entries of an ``\\sclaim``, stripped."""
    return [e.strip() for e in listed.split(",") if e.strip()]


def automatic_supports(text: str) -> List[str]:
    r"""Supports found in a sentence: value claims, then ``cite:<key>``."""
    found = [m.group(1).strip() for m in _VALUE_CLAIM.finditer(text)]
    for match in _CITE.finditer(text):
        found += [CITE_PREFIX + k for k in split_entries(match.group(1))]
    return list(dict.fromkeys(e for e in found if e and e != CITE_PREFIX))


def scan_text(text: str, file: Path) -> List[SentenceClaim]:
    r"""Every ``\sclaim`` call in ``text`` (comments ignored), in order.

    A call whose three arguments cannot be read (unbalanced braces) is
    skipped; TeX itself then reports it.
    """
    clean = strip_comments(text)
    claims: List[SentenceClaim] = []
    for match in _SCLAIM.finditer(clean):
        pos, args = match.end(), []
        for _ in range(3):
            group = _group(clean, pos)
            if group is None:
                break
            args.append(group[0])
            pos = group[1]
        if len(args) != 3:
            continue
        claim_id, listed, sentence = args
        claims.append(
            SentenceClaim(
                claim_id=claim_id.strip(),
                text=" ".join(sentence.split()),
                file=file,
                line=clean.count("\n", 0, match.start()) + 1,
                listed=split_entries(listed),
                automatic=automatic_supports(sentence),
            )
        )
    return claims


def scan_project(project_path: Path) -> List[SentenceClaim]:
    r"""Every ``\sclaim`` in the project's contents, in file order.

    Searched where claim call sites are (``01_manuscript/contents``,
    ``02_supplementary/contents``, ``03_revision/contents``).
    """
    claims: List[SentenceClaim] = []
    for rel in _TEX_DIRS:
        base = Path(project_path) / rel
        if not base.is_dir():
            continue
        for tex in sorted(base.rglob("*.tex")):
            try:
                text = tex.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if "\\sclaim" in text:
                claims.extend(scan_text(text, tex))
    return claims


def problems(claims: Iterable[SentenceClaim]) -> List[str]:
    r"""What makes ``\sclaim`` calls unregistrable, one line per problem.

    * no supports at all, after the automatic ones are added: a sentence
      claim must rest on something (else it is plain prose: drop the
      ``\sclaim``);
    * an empty id;
    * one id used by two different sentences.
    """
    out: List[str] = []
    seen: Dict[str, SentenceClaim] = {}
    for claim in claims:
        where = f"{claim.file}:{claim.line}"
        if not claim.claim_id:
            out.append(f"{where}: \\sclaim has an empty id")
            continue
        if not claim.supports:
            out.append(
                f"{where}: \\sclaim{{{claim.claim_id}}} rests on nothing: list "
                "the value/statistic/figure/table claims, cite:<key> or "
                "file:<path> it rests on, or write it as plain prose"
            )
        first = seen.setdefault(claim.claim_id, claim)
        if first is not claim and first.text != claim.text:
            out.append(
                f"{where}: \\sclaim id {claim.claim_id!r} is also used for a "
                f"different sentence at {first.file}:{first.line}"
            )
    return out


def sentence_claim_specs(
    claims: Iterable[SentenceClaim],
    values: Optional[Dict[str, str]] = None,
    refs: Optional[Dict[str, str]] = None,
    cites: Optional[Dict[str, str]] = None,
) -> List[Dict]:
    r"""``add_claims`` specs for the registrable ``\sclaim`` calls.

    One spec per id (its first call); calls without supports or an id are
    left out (:func:`problems` reports them). The stored text is the
    sentence as a reader sees it (:func:`._reader_text.reader_text`:
    ``\vclaim`` -> its value from ``values``, ``\ref`` / ``\cite`` -> their
    printed labels from ``refs`` / ``cites``); its LaTeX is kept as
    ``value["latex"]``.
    """
    from ._reader_text import reader_text

    specs: Dict[str, Dict] = {}
    for claim in claims:
        if not claim.claim_id or not claim.supports or claim.claim_id in specs:
            continue
        specs[claim.claim_id] = {
            "claim_id": claim.claim_id,
            "claim_type": "sentence",
            "value": {
                "text": reader_text(claim.text, values, refs, cites),
                "latex": claim.text,
            },
            "supports": claim.supports,
            "tex_file": str(claim.file),
            "line_number": claim.line,
            "origin": SCLAIM_ORIGIN,
        }
    return list(specs.values())


@dataclass(frozen=True)
class Citation:
    r"""The first ``\cite`` of one key in the project's contents."""

    key: str
    file: Path
    line: int


#: Directory of LaTeX style files inside a document's contents.
_STYLE_DIR = "latex_styles"


def scan_citations(project_path: Path) -> List[Citation]:
    r"""Every key a ``\cite`` (``\citep``, ``\citet``, ...) names, at its first place.

    Searched where :func:`scan_project` searches; TeX comments are ignored.
    Each key once, in file order. Style files (any ``latex_styles``
    directory) define citation macros rather than cite anything, so they are
    not searched, and a macro parameter (``#1``) is never a key.
    """
    found: Dict[str, Citation] = {}
    for rel in _TEX_DIRS:
        base = Path(project_path) / rel
        if not base.is_dir():
            continue
        for tex in sorted(base.rglob("*.tex")):
            if _STYLE_DIR in tex.relative_to(base).parts[:-1]:
                continue
            try:
                text = tex.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if "\\cite" not in text and "\\clewcite" not in text:
                continue
            clean = strip_comments(text)
            for match in _CITE.finditer(clean):
                line = clean.count("\n", 0, match.start()) + 1
                for key in split_entries(match.group(1)):
                    if "#" in key:
                        continue  # a macro parameter, not a cite key
                    found.setdefault(key, Citation(key=key, file=tex, line=line))
    return list(found.values())


def cited_keys(claims: Iterable[SentenceClaim]) -> List[str]:
    """Every ``cite:`` key the sentence claims rest on, each once."""
    keys = [
        entry[len(CITE_PREFIX) :]
        for claim in claims
        for entry in claim.supports
        if entry.startswith(CITE_PREFIX)
    ]
    return list(dict.fromkeys(keys))


__all__ = [
    "CITE_PREFIX",
    "FILE_PREFIX",
    "SCLAIM_ORIGIN",
    "SentenceClaim",
    "automatic_supports",
    "cited_keys",
    "problems",
    "scan_project",
    "scan_text",
    "sentence_claim_specs",
    "split_entries",
    "strip_comments",
]

# EOF
