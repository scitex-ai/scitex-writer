#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: ./scripts/python/_bib_same_paper.py
"""Do two BibTeX entries describe one paper? (used by _bib_dedup.py)

Two entries that say they are different are different: another DOI, other
authors, another title. "Editorial, 2020" is the title and year of many papers.
In doubt two entries under two keys stay apart, which costs nothing, and two
entries under ONE key stop the merge: the author decides, because BibTeX would
print one of them for both.
"""

import re
import unicodedata
from difflib import SequenceMatcher
from typing import List, Optional, Tuple

_LETTERS = str.maketrans({"ø": "o", "ß": "ss", "ł": "l", "đ": "d", "ı": "i"})
#: What stands between a title and its subtitle, unless a part number follows.
_SUBTITLE = (
    r"\W*[:.?!(\-\u2013\u2014](?!\W*(\d+|part|[ivx]+|erratum|corrigendum|correction"
    r"|reply|response|comments?|retraction)\b)"
)


def _plain(text: str) -> str:
    """``text`` without LaTeX, accents and case."""
    text = re.sub(r"\\(ss|ae|oe|aa|o|l|i|j)(?![a-zA-Z])\s*", r"\1", str(text), flags=re.I)
    text = re.sub(r"\\[a-zA-Z]+\s*|\\.|[{}]", "", text)
    text = unicodedata.normalize("NFKD", text.lower().translate(_LETTERS))
    return "".join(c for c in text if not unicodedata.combining(c))


def doi_id(entry: dict) -> str:
    """The DOI as an identity: no address in front, no case, no LaTeX escapes."""
    doi = str(entry.get("doi", "")).replace("\\", "").strip().lower()
    doi = re.sub(r"^(https?://)?((dx|www)\.)?doi\.org/", "", doi)
    return re.sub(r"^doi:\s*", "", doi).rstrip("./ ")


def _surnames(entry: dict) -> Tuple[List[str], bool]:
    """(last word of each surname, is the list cut with "and others")."""
    names, cut = [], False
    for name in re.split(r"\s+and\s+", _plain(entry.get("author", "")).strip()):
        if name in ("others", "et al", "et al."):
            cut = True
            continue
        words = re.findall(r"[^\W_]+", name.split(",")[0])
        if len(words) > 1 and "," not in name and len(words[-1]) <= 2:
            words.pop()  # "Smith J"
        if words:
            # "Mueller" and "Müller" are one name
            names.append(re.sub(r"([aou])e", r"\1", words[-1]))
    return names, cut


def _same_authors(a: dict, b: dict, one_key: bool) -> Optional[bool]:
    """None when one of the two names no authors."""
    (left, left_cut), (right, right_cut) = _surnames(a), _surnames(b)
    if not left or not right:
        return None
    if left == right:
        return True
    shorter, longer = sorted((left, right), key=len)
    if left_cut or right_cut or one_key:
        return longer[: len(shorter)] == shorter
    return False


def _same_title(a: dict, b: dict) -> Optional[bool]:
    """None when one has no title. Spelling and a subtitle may differ."""
    titles = [_plain(e.get("title", "")) for e in (a, b)]
    left, right = (re.findall(r"[^\W_]+", title) for title in titles)
    if not left or not right:
        return None
    if len(left) != len(right):
        shorter = min(left, right, key=len)
        whole = r"\W*" + r"[\W_]+".join(shorter) + _SUBTITLE
        if any(re.match(whole, title) for title in titles):
            return True
        return "".join(left) == "".join(right)  # "data base", "database"
    return all(
        x == y or (len(x) > 3 and SequenceMatcher(None, x, y).ratio() >= 0.8)
        for x, y in zip(left, right)
    )


_PLACE = ("journal", "booktitle", "volume", "number", "pages")


def _contradict(a: dict, b: dict, fields: Tuple[str, ...] = _PLACE) -> bool:
    """True when journal, volume, issue or pages are given and differ."""
    for field in fields:
        x, y = (re.sub(r"[\W_]", "", _plain(e.get(field, ""))) for e in (a, b))
        if x and y and x != y:
            return True
    return False


def _years_apart(a: dict, b: dict) -> int:
    years = [re.search(r"\d{4}", str(e.get("year", ""))) for e in (a, b)]
    return abs(int(years[0][0]) - int(years[1][0])) if all(years) else 0


def same_paper(a: dict, b: dict, one_key: bool, stub: bool = False) -> bool:
    """True when ``a`` and ``b`` may be merged into one entry.

    ``one_key``: both have the same cite key. ``stub``: one is a placeholder of
    scitex-scholar, whose other fields say nothing yet.
    """
    left, right = doi_id(a), doi_id(b)
    if left and right and left != right:
        return False
    if stub:
        return True
    authors, title = _same_authors(a, b, one_key), _same_title(a, b)
    if left and right:
        return not (authors is False and title is False)
    if authors is False or title is False:
        return False
    if one_key:
        return _years_apart(a, b) <= 1  # a preprint and its paper
    known_alike = bool(authors) or not (a.get("author") or b.get("author"))
    return known_alike and not _contradict(a, b)


#: DOIs of preprints: bioRxiv and medRxiv, arXiv, PsyArXiv and other OSF
#: servers, EarthArXiv, Research Square, Preprints.org, SSRN, ChemRxiv,
#: TechRxiv, Authorea. 10.1101 with letters after it is a journal of the
#: same publisher (Genome Research).
_PREPRINT = re.compile(
    r"10\.(1101/\d|64898/|48550/|31234/|31219/|31223/|21203/|20944/|2139/|26434/"
    r"|36227/|22541/)"
)


def is_preprint(entry: dict) -> bool:
    """True when the DOI is one of a preprint server."""
    return bool(_PREPRINT.match(doi_id(entry)))


def one_work(a: dict, b: dict) -> Tuple[bool, str]:
    """(are two DOIs those of one work, what is missing to say so).

    A preprint and its journal version have one title and the same authors. A
    correction or a reply has another title, and two pieces called "Editorial"
    have other volumes or pages.
    """
    if not (doi_id(a) and doi_id(b)):
        return False, ""
    left, right = (
        "".join(re.findall(r"[^\W_]+", _plain(e.get("title", "")))) for e in (a, b)
    )
    authors = _same_authors(a, b, one_key=False)
    if (left and right and left != right) or authors is False:
        return False, ""
    missing = [
        word
        for word, given in (("title", left and right), ("authors", authors is not None))
        if not given
    ]
    if missing:
        return False, " and no ".join(missing)
    if is_preprint(a) or is_preprint(b):
        return True, ""
    return not _contradict(a, b, ("volume", "pages")), ""


def described(entry: dict, source: str = "") -> str:
    """One line that tells the author which entry is meant."""
    title = re.sub(r"\s+", " ", str(entry.get("title", ""))).strip() or "no title"
    names, _ = _surnames(entry)
    author = re.sub(r"\s+", " ", str(entry.get("author", ""))).split(" and ")[0]
    parts = [f'"{title}"']
    if author.strip():
        parts.append(author.strip() + (" and others" if len(names) > 1 else ""))
    if entry.get("year"):
        parts.append(str(entry["year"]))
    if entry.get("doi"):
        parts.append(f"doi {entry['doi']}")
    line = ", ".join(parts)
    return f"{line} (in {source})" if source else line


__all__ = ["described", "doi_id", "is_preprint", "one_work", "same_paper"]

# EOF
