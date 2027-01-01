"""What a BibTeX entry says, in the words a person reads."""

from __future__ import annotations

import re
import unicodedata

_NAME = re.compile(r"([A-Za-z][\w-]*)\s*=\s*")
_BARE = re.compile(r"[^,}\n]*")
_ACCENTS = {
    "`": "\u0300",
    "'": "\u0301",
    "^": "\u0302",
    "~": "\u0303",
    "=": "\u0304",
    "u": "\u0306",
    ".": "\u0307",
    '"': "\u0308",
    "r": "\u030a",
    "H": "\u030b",
    "v": "\u030c",
    "d": "\u0323",
    "c": "\u0327",
    "k": "\u0328",
}
_LETTERS = {
    "textendash": "–",
    "textemdash": "—",
    "alpha": "α",
    "gamma": "γ",
    "delta": "δ",
    "theta": "θ",
    "times": "×",
    "beta": "β",
    "mu": "μ",
    "ss": "ß",
    "ae": "æ",
    "AE": "Æ",
    "oe": "œ",
    "OE": "Œ",
    "aa": "å",
    "AA": "Å",
    "o": "ø",
    "O": "Ø",
    "l": "ł",
    "L": "Ł",
}
#: \'e, \'{e}, \"{\i}, \c{c}, \v s
_ACCENTED = re.compile(
    r"\\(?:([`'^~=.\"])|([urHvdck])(?=[\s{]))\s*(?:\{\s*\\?(\w)\s*\}|\\?(\w))"
)
_LETTER = re.compile(r"\\(" + "|".join(_LETTERS) + r")(?![A-Za-z])(?:\{\}|\s+)?")


def fields_of(block: str) -> dict[str, str]:
    """``{"title": ..., "author": ...}`` as written, for one ``@type{key, ...}``."""
    fields: dict[str, str] = {}
    at = block.find(",") + 1
    while at > 0 and (name := _NAME.search(block, at)):
        value, at = value_at(block, name.end())
        fields.setdefault(name[1].lower(), value.strip())
    return fields


def value_at(text: str, start: int) -> tuple[str, int]:
    """The value that begins at ``start`` and where it ends: its braces are counted."""
    opening = text[start : start + 1]
    if opening not in ("{", '"') or not opening:
        bare = _BARE.match(text, start)
        return bare[0], bare.end()
    depth, at = 0, start + 1
    while at < len(text):
        letter = text[at]
        if letter == "\\":
            at += 2
            continue
        if depth == 0 and letter == ("}" if opening == "{" else '"'):
            break
        depth += {"{": 1, "}": -1}.get(letter, 0)
        at += 1
    return text[start + 1 : at], at + 1


def plain(text: str) -> str:
    r"""Without braces and commands: ``{\'E}tude of {DNA}`` is ``Étude of DNA``."""

    def accented(found: re.Match) -> str:
        mark = _ACCENTS[found[1] or found[2]]
        return unicodedata.normalize("NFC", (found[3] or found[4]) + mark)

    text = _ACCENTED.sub(accented, text)
    text = _LETTER.sub(lambda found: _LETTERS[found[1]], text)
    # What stands for itself is put aside while the commands go.
    text = re.sub(r"\\([&%$#_{}])", lambda found: f"\0{ord(found[1])}\0", text)
    text = re.sub(r"\\[A-Za-z]+\*?\s*", "", text)
    text = re.sub(r"[{}$\\]", "", text).replace("~", " ")
    text = text.replace("---", "—").replace("--", "–")
    text = re.sub("\0(\\d+)\0", lambda found: chr(int(found[1])), text)
    return re.sub(r"\s+", " ", text).strip()


def authors(text: str) -> list[str]:
    """``Doe, Jane and Roe, Richard`` is ``["Jane Doe", "Richard Roe"]``."""
    names = []
    for one in re.split(r"\s+and\s+", text.strip()):
        # A name in braces is one name: {The Basil Group, Kyoto}
        whole = one.startswith("{") and one.endswith("}")
        last, comma, first = one.partition(",")
        name = plain(one if whole or not comma else f"{first} {last}")
        if name:
            names.append("et al." if name == "others" else name)
    return names


# EOF
