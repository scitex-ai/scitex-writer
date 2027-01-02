#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_cjk_text.py
# Purpose: Print Japanese, Chinese and Korean text in the full compile and in
#          the page preview, by the same rule.

r"""Japanese, Chinese and Korean letters in a paper.

pdfLaTeX has no such letters. It reports each one as an error, leaves it out,
and latexmk then stops before BibTeX: one Japanese sentence cost a paper that
sentence, its reference list and every number.

:func:`prepare_cjk` looks at the text that is printed (not at the user's
language) and, when it holds such letters:

* marks the document ``% !TeX program = xelatex``, the line the compile
  scripts choose the program by (``modules/latex_program.src``), and loads
  ``xeCJK`` with the first font of :data:`FONTS` that the machine has. A
  machine without one stops with a sentence that names what is missing;
* keeps an author's name in such letters whole in the reference list, because
  BibTeX abbreviates names by bytes and would cut the letter;
* raises :class:`CjkNotPossible`, before LaTeX runs, for a journal template
  that accepts only pdfLaTeX.

A document without such letters is returned as it is. A document that sets a
font for them itself is left alone, apart from the marker when that needs
XeLaTeX. ``xeCJK`` alone sets none: it then takes a Chinese font that lacks
Japanese letters, and ``fontspec`` alone has no such letter at all, so both get
the font here, unless the paper's own main font has the letters. The punctuation
that ``packages.tex`` maps for pdfLaTeX does not count as a letter.
"""

import re
import unicodedata
from pathlib import Path
from typing import Optional

PROGRAM_MARKER = "% !TeX program = xelatex"
SENTINEL = "%% scitex-writer: Japanese, Chinese and Korean letters"

#: Kana, Han, Hangul, Bopomofo and the full-width forms, without the
#: punctuation that 00_shared/latex_styles/packages.tex maps for pdfLaTeX.
_PUNCTUATION = "\u3003-\u300b\u3012-\u303f"
_KANA = "\u3040-\u30ff\u31f0-\u31ff\uff66-\uff9f"
_HANGUL = "\u1100-\u11ff\u3130-\u318f\uac00-\ud7af"
_HAN = "\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0003ffff"
_OTHER = "\u3100-\u312f\u31a0-\u31bf\u3200-\u33ff\uff01-\uff07\uff0a\uff0b\uff0d-\uff19\uff1b-\uff65"
CJK = re.compile(f"[{_PUNCTUATION}{_KANA}{_HANGUL}{_HAN}{_OTHER}]")

_LETTER = f"[\u3001\u3002\uff08\uff09\uff0c{CJK.pattern[1:]}"

_COMMENT = re.compile(r"(?<!\\)%.*")
_BEGIN_DOCUMENT = re.compile(r"(?m)^[ \t]*\\begin\{document\}")
_FILE_NOTE = re.compile(r"(?m)^% File: (.+)$")
_PACKAGES = re.compile(r"\\(?:usepackage|RequirePackage)\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
_CLASS = re.compile(r"\\documentclass\s*(?:\[([^\]]*)\])?\s*\{([^}]*)\}")
_BIBLIOGRAPHY = re.compile(r"(?m)^([^%\n]*\\bibliography\{)([^}]+)(\})")
_CITED = re.compile(r"\\(?:no)?[A-Za-z]*cite[A-Za-z]*\*?\s*(?:\[[^\]]*\]\s*)*\{([^}]*)\}")
_ENTRY = re.compile(r"(?m)^[ \t]*@(\w+)\s*[{(]\s*([^,\s]+)\s*,")
#: Fields no bibliography style prints.
_UNPRINTED = re.compile(r"(?i)^(?:abstract|keywords?|file|annot\w*|note_\w+)$")
_FIELD = re.compile(r"(?m)([A-Za-z][\w-]*)\s*=\s*(?=[{\"])")

#: Packages that set such letters themselves; the second group needs XeLaTeX.
_OWN_PDFTEX = {"CJK", "CJKutf8", "bxcjkjatype", "luatexja", "luatexja-fontspec", "kotex", "ctex"}
_OWN_XETEX = {"xeCJK", "zxjatype", "fontspec", "xltxtra"}
#: Commands by which a paper chooses a font for such letters itself.
_OWN_FONT = re.compile(
    r"\\(?:setCJK\w+|newCJK\w+|newfontfamily|newfontface|fontspec|XeTeXinterchar\w*|font)"
    r"(?![A-Za-z])"
)
_MAIN_FONT = re.compile(r"\\set(?:main|roman|sans|mono)font(?![A-Za-z])")

#: Fonts tried in this order: (roman, sans serif). Each ships with
#: fonts-noto-cjk, fonts-ipaexfont or TeX Live's own collections. The sans serif
#: font stands last among the roman ones: better than no letters.
FONTS = {
    "ja": (
        ("Noto Serif CJK JP", "Harano Aji Mincho", "IPAexMincho", "Noto Sans CJK JP"),
        ("Noto Sans CJK JP", "Harano Aji Gothic", "IPAexGothic"),
    ),
    "zh-hans": (
        ("Noto Serif CJK SC", "FandolSong", "Noto Sans CJK SC"),
        ("Noto Sans CJK SC", "FandolHei"),
    ),
    "zh-hant": (("Noto Serif CJK TC", "Noto Sans CJK TC"), ("Noto Sans CJK TC",)),
    "ko": (
        ("Noto Serif CJK KR", "UnBatang", "Noto Sans CJK KR"),
        ("Noto Sans CJK KR", "UnDotum"),
    ),
}
NAMES = {"ja": "Japanese", "zh-hans": "Chinese", "zh-hant": "Chinese", "ko": "Korean"}


class CjkNotPossible(RuntimeError):
    """The paper holds letters that its template cannot print."""


def visible(text: str) -> str:
    """``text`` without its comments, every other character at its line."""
    return _COMMENT.sub("", text)


def language_of(text: str) -> str:
    """Which of :data:`FONTS` prints ``text``: decided by its letters.

    Han letters alone may be Japanese or Chinese; the one whose character set
    holds most of them is taken, Japanese first. A few kana or Hangul in a
    paper of another language (a name, a title it cites) do not decide.
    """
    kana, hangul = (len(re.findall(f"[{s}]", text)) for s in (_KANA, _HANGUL))
    if hangul > kana:
        return "ko"
    han = "".join(re.findall(f"[{_HAN}]", text))
    if kana * 10 >= max(len(han), 1):
        return "ja"
    sets = (("ja", "cp932"), ("zh-hans", "gb2312"), ("zh-hant", "big5"))
    held = {name: len(han.encode(code, "ignore")) for name, code in sets}
    return max(held, key=held.get)


def _place(content: str, position: int) -> str:
    """The source file the flattener noted before ``position``."""
    notes = _FILE_NOTE.findall(content, 0, position)
    return notes[-1].strip().removeprefix("./") if notes else ""


def _loaded_packages(preamble: str) -> set:
    names = set()
    for group in _PACKAGES.findall(preamble):
        names.update(name.strip() for name in group.split(","))
    return names


def own_set_up(text: str) -> bool:
    """True when ``text`` may bring a font for such letters itself."""
    packages = _loaded_packages(text)
    return bool(packages & _OWN_PDFTEX) or bool(
        packages & _OWN_XETEX and (_OWN_FONT.search(text) or _MAIN_FONT.search(text))
    )


def _project_text(path, read_text):
    if read_text is not None:
        return read_text(path, errors="replace")
    return path.read_text(encoding="utf-8", errors="replace")


def _pdflatex_only(preamble: str, folders, *, read_text=None) -> Optional[str]:
    """The template or style that accepts only pdfLaTeX, or ``None``."""
    match = _CLASS.search(preamble)
    name = match.group(2).strip() if match else ""
    options = {o.strip() for o in (match.group(1) or "").split(",")} if match else set()
    if options & {"pdflatex", "pdftex"} or "\\RequirePDFTeX" in preamble:
        return name
    files = [f"{name}.cls"] + [f"{p}.sty" for p in sorted(_loaded_packages(preamble))]
    for folder in folders:
        for filename in files:
            source = Path(folder) / filename
            try:
                text = _project_text(source, read_text)
            except OSError:
                continue
            if "\\RequirePDFTeX" in visible(text):
                return source.stem
    return None


def _entries(bib: str):
    """``(key, start, end)`` of every entry of a .bib text."""
    starts = [(m.group(2), m.start()) for m in _ENTRY.finditer(bib)]
    ends = [start for _, start in starts[1:]] + [len(bib)]
    return [(key, start, end) for (key, start), end in zip(starts, ends)]


def _fields(entry: str):
    """``(name, start, end)`` of every braced or quoted value in an entry."""
    position = 0
    while match := _FIELD.search(entry, position):
        start, depth = match.end(), 0
        quoted = entry[start] == '"'
        end = start + 1 if quoted else start
        while end < len(entry):
            char = entry[end]
            if char == "\\":
                end += 1
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0 and not quoted:
                    break
            elif char == '"' and quoted and depth == 0:
                break
            end += 1
        yield match.group(1), start + 1, min(end, len(entry))
        position = end + 1


def _whole_names(names: str) -> str:
    """A name list in which a name in such letters is one unit for BibTeX."""
    kept = []
    for name in re.split(r"\s+and\s+", names):
        stripped = name.strip()
        if CJK.search(stripped) and not re.fullmatch(r"\{[^{}]*\}", stripped):
            plain = re.sub(r"\s*,\s*", " ", stripped).replace("{", "").replace("}", "")
            name = "{" + plain + "}"
        kept.append(name)
    return " and ".join(kept)


def printed_references(content: str, root: Path, *, read_text=None) -> tuple:
    r"""``(letters, files)`` of the cited references of ``content``.

    ``letters`` is the printed text of the cited entries that hold such
    letters; ``files`` maps the name in ``\bibliography`` to the text of that
    file with the names in such letters kept whole, where that differs.
    """
    match = _BIBLIOGRAPHY.search(content)
    if not match:
        return "", {}
    cited = {k.strip() for g in _CITED.findall(visible(content)) for k in g.split(",")}
    letters, files = [], {}
    for name in (n.strip() for n in match.group(2).split(",")):
        path = root / (name if name.endswith(".bib") else f"{name}.bib")
        try:
            bib = _project_text(path, read_text)
        except OSError:
            continue
        changed = bib
        for key, start, end in reversed(_entries(bib)):
            if key not in cited and "*" not in cited:
                continue
            entry = bib[start:end]
            for field, first, last in reversed(list(_fields(entry))):
                value = entry[first:last]
                if _UNPRINTED.match(field) or not CJK.search(value):
                    continue
                letters.append(value)
                if field.lower() in ("author", "editor"):
                    whole = _whole_names(value)
                    changed = changed[: start + first] + whole + changed[start + last :]
        if changed != bib:
            files[name] = changed
    return "\n".join(letters), files


def _font_choice(name: str, fonts) -> str:
    r"""TeX that sets ``\stxw<name>`` to the first installed font of ``fonts``."""
    lines = [f"  \\let\\stxw{name}\\relax"]
    for font in fonts:
        lines.append(
            f"  \\ifx\\stxw{name}\\relax\\IfFontExistsTF{{{font}}}"
            f"{{\\def\\stxw{name}{{{font}}}}}{{}}\\fi"
        )
    return "\n".join(lines)


def _signs(text: str) -> str:
    r"""The ``\stxw@cjkuse`` lines: what is not Latin and no such letter.

    TeX decides about each (see ``cjk.tex``). Greek letters and mathematical
    signs belong to ``_symbol_text``, which asks the Latin font first.
    """
    from _symbol_text import SYMBOLS

    signs = {
        char
        for char in set(re.findall(r"[^\x00-\xff]", text)) - set(SYMBOLS)
        if unicodedata.category(char)[0] in "LNPS"
        and not re.match(f"[{_KANA}{_HANGUL}{_HAN}]", char)
    }
    return "\n".join(f"\\stxw@cjkuse{{{ord(char):04X}}}" for char in sorted(signs))


def preamble_block(text: str, spoken: str = "", signs: str = "") -> str:
    r"""The preamble lines that print ``text``'s letters with XeLaTeX.

    ``scripts/tex/cjk.tex`` with the fonts and the language of ``spoken``
    (default: ``text``), and a line for each sign of ``signs``.
    """
    language = language_of(spoken or text)
    roman, sans = FONTS[language]
    # In a paper written mostly in Latin letters, the quotes, dashes and dots
    # both scripts use stay those of the Latin font.
    latin = len(re.findall("[A-Za-z]", text)) > len(CJK.findall(text))
    template = Path(__file__).resolve().parents[1] / "tex" / "cjk.tex"
    block = template.read_text(encoding="utf-8")
    for name, value in (
        ("@LANGUAGE@", NAMES[language]),
        ("@LOCALE@", language),
        ("@ROMAN@", _font_choice("CJKroman", roman)),
        ("@SANS@", _font_choice("CJKsans", sans)),
        ("@LATINQUOTES@", "true" if latin else "false"),
        ("@FIRST@", f"{ord(CJK.search(text).group(0)):04X}"),
        ("@SIGNS@", _signs(signs or text)),
    ):
        block = block.replace(name, value)
    return f"{SENTINEL}\n{block}\n"


def joined_lines(body: str) -> str:
    """A line end between two such letters is no space in print.

    TeX makes one of it; ``%`` takes it away and keeps the line numbers.
    """
    return re.sub(f"(?m)^([^%\n]*{_LETTER})\n(?=[ \t]*{_LETTER})", r"\1%\n", body)


def prepare_cjk(
    content: str, root: Path = Path("."), document_dir=None, beside: str = "", *, read_text=None
) -> str:
    r"""``content`` ready to print its Japanese, Chinese or Korean letters.

    ``root`` is the folder ``\bibliography`` names are relative to;
    ``document_dir`` (``01_manuscript``) is searched for the template and gets
    the reference file with whole names, in its ``logs`` folder. ``beside`` is
    the rest of the paper when ``content`` is one section of it: the whole
    paper decides whether its Han letters are Japanese or Chinese.
    """
    begin = _BEGIN_DOCUMENT.search(content)
    if begin is None or SENTINEL in content:
        return content
    text = visible(content)
    begin_visible = _BEGIN_DOCUMENT.search(text)
    preamble, body = text[: begin_visible.start()], text[begin_visible.start() :]
    # A title is often a macro of the preamble. A mapping of single characters
    # (\DeclareUnicodeCharacter) names them by number, so it does not count.
    first = CJK.search(body) or CJK.search(preamble)
    references, files = printed_references(content, Path(root), read_text=read_text)
    if first is None and not references:
        return content

    packages = _loaded_packages(preamble)
    if packages & _OWN_PDFTEX:
        return content
    if packages & _OWN_XETEX and _OWN_FONT.search(text):
        return f"{PROGRAM_MARKER}\n{content}"

    root = Path(root)
    folders = [root, root / "00_shared", root / "00_shared" / "latex_styles"]
    if document_dir is not None:
        folders += [Path(document_dir), Path(document_dir) / "contents"]
    template = _pdflatex_only(preamble, folders, read_text=read_text)
    own_text = "\n".join([body, *CJK.findall(preamble), visible(beside)])
    letters = "\n".join([body, *CJK.findall(preamble), references])
    # What the paper says decides; a cited name does so only when alone.
    spoken = own_text if CJK.search(own_text) else letters
    if template is not None:
        letter = CJK.search(letters).group(0)
        place = _place(content, content.find(letter)) if letter in content else ""
        where = f" in {place}" if place else " in the reference list" if not first else ""
        raise CjkNotPossible(
            f"The template '{template}' accepts only pdfLaTeX, which cannot print "
            f"{NAMES[language_of(spoken)]} letters ('{letter}'{where})"
        )

    from _symbol_text import _cited_text

    if files and document_dir is not None:
        content = _use_whole_names(content, files, root, Path(document_dir))
        begin = _BEGIN_DOCUMENT.search(content)
    return (
        f"{PROGRAM_MARKER}\n"
        + content[: begin.start()]
        + preamble_block(letters, spoken, text + _cited_text(content, root, read_text=read_text))
        + joined_lines(content[begin.start() :])
    )


def _use_whole_names(content: str, files: dict, root: Path, document_dir: Path) -> str:
    r"""Point ``\bibliography`` at copies of ``files`` in the logs folder."""
    folder = document_dir / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    relative = folder.resolve().relative_to(root.resolve()).as_posix()

    def replace(match):
        names = []
        for name in (n.strip() for n in match.group(2).split(",")):
            if name in files:
                stem = Path(name).name.removesuffix(".bib") + "_printed"
                (folder / f"{stem}.bib").write_text(files[name], encoding="utf-8")
                dot = "./" if name.startswith("./") else ""
                name = f"{dot}{relative}/{stem}"
            names.append(name)
        return match.group(1) + ",".join(names) + match.group(3)

    return _BIBLIOGRAPHY.sub(replace, content, count=1)


__all__ = [
    "CJK",
    "CjkNotPossible",
    "FONTS",
    "PROGRAM_MARKER",
    "language_of",
    "own_set_up",
    "preamble_block",
    "prepare_cjk",
    "printed_references",
]

# EOF
