#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_printed_text.py
# Purpose: LaTeX source -> the characters it prints, to count them.

r"""The characters a LaTeX text prints, without white space.

For the length of a Japanese text (``_character_count.py``). What a command
gives:

* a heading, a footnote and the caption of a figure or table: their characters;
* the author's own macro: what it prints;
* ``\vclaim`` / ``\clewval``: the characters of the value (1 when unknown);
* a formula: each letter, digit and sign, ``\alpha`` as 1 and ``\sin`` as 3;
* ``\ref``: 1, ``\eqref``: 3, whatever number LaTeX gives it;
* ``\cite``, ``\label``, comments, picture files and the cells of a table: 0.
"""

import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _printed_claims import _NOT_PRINTED, _argument, _definitions, _expand  # noqa: E402
from _unwritten_rule import load  # noqa: E402

#: Stands for one printed character whose shape does not matter here.
ONE = "\u25a1"

#: What stands before the printed text of a command: "o" an optional and "s" a
#: braced argument that is not printed.
_ARGUMENTS = {
    **dict.fromkeys(
        "label vspace hspace bibliography bibliographystyle stepcounter "
        "refstepcounter index phantom hphantom vphantom input include "
        "thispagestyle pagestyle pagenumbering hypersetup sisetup tag cline "
        "selectlanguage hypertarget foreignlanguage href clewmark clewsentence "
        "clewcite clewfig".split(),
        "s",
    ),
    **dict.fromkeys(
        "setlength addtolength setcounter addtocounter fontsize resizebox "
        "multicolumn sclaim".split(),
        "ss",
    ),
    **dict.fromkeys(
        "includegraphics includesvg includepdf color textcolor colorbox "
        "rotatebox usepackage captionsetup todo cmidrule".split(),
        "os",
    ),
    **dict.fromkeys(
        "part chapter section subsection subsubsection paragraph subparagraph "
        "caption footnote footnotemark footnotetext hyperref".split(),
        "o",
    ),
    "addcontentsline": "sss",
    "pdfbookmark": "oss",
    "fcolorbox": "oss",
    "rule": "oss",
    "captionof": "so",
    "scalebox": "so",
    "raisebox": "soo",
    "parbox": "ooos",
    "makebox": "oo",
    "framebox": "oo",
}
#: How many arguments of an environment are not printed.
_ENVIRONMENTS = {
    **dict.fromkeys("minipage multicols spacing array alignedat".split(), 1),
    **dict.fromkeys("list textblock CJK CJK*".split(), 2),
}


def _starred(names):
    return {f"{name}{star}" for name in names.split() for star in ("", "*")}


_FLOATS = _starred(
    "figure table wrapfigure wraptable sidewaysfigure sidewaystable longtable SCfigure"
)
_NO_TEXT = _starred("tabular tabularx tabulary tblr filecontents") | {
    "tikzpicture",
    "picture",
    "thebibliography",
}
_FORMULAS = _starred(
    "math displaymath equation align gather multline eqnarray flalign alignat"
)
#: In a formula: commands that print nothing themselves; the names that do.
_NO_SIGN = set(
    "frac dfrac tfrac cfrac binom left right middle big Big bigg Bigg bigl bigr Bigl "
    "Bigr biggl biggr Biggl Biggr bigm mathrm mathbf mathit mathsf mathtt mathcal "
    "mathbb mathfrak mathscr mathnormal boldsymbol bm text textrm textbf textit "
    "textsf mbox hbox operatorname hat bar vec tilde dot ddot widehat widetilde "
    "overline underline overset underset stackrel substack limits nolimits "
    "displaystyle textstyle scriptstyle scriptscriptstyle quad qquad enspace "
    "nonumber notag hline hfill par boxed ensuremath noclaim relax not "
    "mathop mathbin mathrel mathord mathopen mathclose".split()
)
_NAMES = set(
    "arccos arcsin arctan arg cos cosh cot coth csc deg det dim exp gcd hom inf ker lg "
    "lim liminf limsup ln log max min Pr sec sin sinh sup tan tanh bmod pmod".split()
)
#: In the text: commands that print a character.
_CHARACTERS = {
    **dict.fromkeys(
        "ldots dots S P copyright pounds dag ddag ss ae AE oe OE o O aa AA l L i j "
        "slash textellipsis textbackslash textasciitilde textasciicircum textbar "
        "textless textgreater textbullet textdegree textmu textmicro texttimes textpm "
        "textdiv textdagger textdaggerdbl textendash textemdash textquoteleft "
        "textquoteright textquotedblleft textquotedblright textregistered "
        "texttrademark textcopyright textohm texteuro textyen textnumero "
        "textquotesingle textperiodcentered textunderscore textsection "
        "textparagraph textonehalf textcelsius textminus textrightarrow "
        "textleftarrow guillemotleft guillemotright".split(),
        ONE,
    ),
    "LaTeX": "LaTeX",
    "TeX": "TeX",
}

_COMMAND = re.compile(r"\\([A-Za-z@]+)\*?|\\(.)", re.S)
CITE = re.compile(r"(?i)[a-z]*cite[a-z]*")
_REF = re.compile(r"[A-Za-z]*[rR]ef")
_LENGTH = re.compile(
    r"\\(?:[vhm]skip|m?kern|(?:par|baseline)skip|parindent)"
    r"\s*=?\s*-?[\d.]+\s*(?:pt|em|ex|mu|mm|cm|in|bp|pc|sp|\\[a-z]+)"
    r"(?:\s*(?:plus|minus)\s*-?[\d.]+\s*[a-z]{2,4})*"
)
_LITERAL = re.compile(
    r"\\begin\{(?P<name>verbatim\*?|lstlisting)\}(?P<block>.*?)\\end\{(?P=name)\}"
    r"|\\verb\*?(?P<mark>[^A-Za-z*\s])(?P<inline>.*?)(?P=mark)",
    re.S,
)
#: A new line, with the space it may ask for.
_NEW_LINE = re.compile(r"\\\\\*?(?:\s*\[[^\]\n]*\])?")
#: Commands whose bracket is printed.
_PRINTED_OPTION = re.compile(r"(\\(?:item|sqrt)(?![A-Za-z@]))\s*\[([^\]]*)\]")
_CAPTION = re.compile(r"\\caption(of)?\*?(?![A-Za-z@])")
_LIGATURES = {"---": "—", "--": "–", "``": "“", "''": "”"}


def _skip(text, at, arguments):
    """The place after the ``arguments`` ("o", "s") that follow ``at``."""
    for kind in arguments:
        _, at = _argument(text, at, "[]" if kind == "o" else "{}")
    return at


def _block_end(text, name, at):
    r"""``(end of the content, place after \end{name})``, nesting respected."""
    depth = 1
    marks = re.compile(rf"\\(begin|end)\{{{re.escape(name)}\}}")
    for match in marks.finditer(text, at):
        depth += 1 if match[1] == "begin" else -1
        if not depth:
            return match.start(), match.end()
    return len(text), len(text)


def _captions(text):
    """The captions of a figure or table; nothing else in it is the text."""
    found = []
    for match in _CAPTION.finditer(text):
        start = _skip(text, match.end(), "so" if match[1] else "o")
        found.append(_argument(text, start)[0] or "")
    return "\n".join(found)


def _claim(text, at, name, values):
    r"""``(value, place after it)`` of a ``\vclaim`` or ``\clewval``."""
    style = "clew"
    if name == "vclaim":
        style, at = _argument(text, at, "[]")
        style = style or "nature"
    claim, at = _argument(text, at)
    key = (claim or "").strip()
    if name == "clewval":
        key = re.sub(r"[^a-zA-Z0-9]", "", key)
    return values.get(key, {}).get(style) or ONE, at


def _plain(text, values):
    """``text`` (no comments, own macros written out) as the characters it prints."""
    out, at, formula = [], 0, False
    while at < len(text):
        char = text[at]
        if char == "$":
            at += 2 if text.startswith("$$", at) else 1
            formula = not formula
            continue
        if char != "\\":
            ligature = next(
                (s for s in _LIGATURES if not formula and text.startswith(s, at)), None
            )
            if ligature:
                out.append(_LIGATURES[ligature])
            elif char not in "{}~&^_#":
                out.append(char)
            at += len(ligature or char)
            continue

        match = _COMMAND.match(text, at)
        if not match:
            break
        name, sign, at = match[1], match[2], match.end()
        if sign is not None:
            if sign in "([":
                formula = True
            elif sign in ")]":
                formula = False
            elif sign in "$&%#_{}" or (sign == "|" and formula):
                out.append(sign)
        elif name == "begin":
            name, at = _argument(text, at)
            if name in _FLOATS or name in _NO_TEXT:
                end, after = _block_end(text, name, at)
                if name in _FLOATS:
                    out.append(_plain(_captions(text[at:end]), values))
                at = after
            elif name in _FORMULAS:
                formula = True
                at = _skip(text, at, "s" if name.startswith("alignat") else "")
            else:
                at = _skip(text, at, "o" + "s" * _ENVIRONMENTS.get(name, 0))
        elif name == "end":
            name, at = _argument(text, at)
            formula = formula and name not in _FORMULAS
        elif name in ("vclaim", "clewval"):
            value, at = _claim(text, at, name, values)
            out.append(value)
        elif name in _ARGUMENTS:
            at = _skip(text, at, _ARGUMENTS[name])
        elif CITE.fullmatch(name):
            at = _skip(text, at, "oos")
        elif _REF.fullmatch(name):
            keys, at = _argument(text, at)
            number = ONE * len([k for k in (keys or "").split(",") if k.strip()])
            out.append(f"({number})" if name == "eqref" else number)
        elif formula:
            if name in ("left", "right") and text.startswith(".", at):
                at += 1
            elif name in _NAMES:
                out.append(name)
            elif name not in _NO_SIGN:
                out.append(ONE)
        elif name in _CHARACTERS:
            out.append(_CHARACTERS[name])
        else:
            option, after = _argument(text, at, "[]")
            if option is not None and text.startswith("{", after):
                at = after
    return "".join(out)


def usable_macros(definitions):
    """The author's macros by name; a command known here keeps its meaning."""
    known = {*_ARGUMENTS, *_CHARACTERS, "begin", "end", "item", "vclaim", "clewval"}
    return {
        name: (meaning, default)
        for name, meaning, default in definitions
        if name not in known and "@" not in name and not CITE.fullmatch(name)
    }


def printed_text(text, macros=None, values=None):
    r"""The characters ``text`` (LaTeX) prints, without any white space.

    ``macros``: ``{name: (meaning, default)}`` of the author's own commands.
    ``values``: ``{claim id: {style: characters}}`` of the claims.
    """
    text = load().mask_comments(text)
    text = _LITERAL.sub(
        lambda m: ONE * len("".join((m["block"] or m["inline"] or "").split())), text
    )
    text = _NEW_LINE.sub(" ", _NOT_PRINTED.sub(" ", text))
    own, text = _definitions(text)
    text = _expand(text, {**(macros or {}), **usable_macros(own)})
    text = _PRINTED_OPTION.sub(r"\1 \2 ", _LENGTH.sub(" ", text))
    plain = unicodedata.normalize("NFC", _plain(text, values or {}))
    # Cc, Cf: control and format signs; Mn, Me: marks on the letter before them.
    return "".join(
        c
        for c in plain
        if not c.isspace() and unicodedata.category(c) not in ("Cc", "Cf", "Mn", "Me")
    )


__all__ = ["CITE", "ONE", "printed_text", "usable_macros"]

# EOF
