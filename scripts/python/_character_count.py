#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_character_count.py
# Purpose: Count a Japanese paper in characters, as Japanese forms do.

r"""How long a Japanese text is: its printed characters, not "words".

``texcount`` counts each kana or kanji as one word, each Latin word as one and
no punctuation, which is neither words nor characters. A Japanese form sets its
limit in characters (文字数), so a Japanese paper is counted like this:

    Every printed character counts as one, punctuation, Latin letters and
    digits included; white space and line breaks do not count.

``_printed_text.py`` says what each LaTeX command counts as.

The unit is decided for each document (:func:`count_document`): characters when
its text is Japanese (it holds kana, and most of its letters are kana or kanji),
words otherwise. ``limits.unit`` (``characters`` | ``words`` | ``auto``) in
``config/config_<doc_type>.yaml`` wins over that.

Run as a program::

    python3 _character_count.py <project_dir> <doc_type> [<wordcount_dir>]

It prints ``unit<TAB>words`` or, for characters, the unit and each count. With
the folder it also writes the count files, ``unit.txt`` and, for a Japanese
text, the Japanese line of the first page (``line.txt``). A document counted in
words gets none of these files here.
"""

import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _cjk_text import _HAN, _KANA, language_of  # noqa: E402
from _confine_rule import load as load_confine_rule  # noqa: E402
from _expand_inputs import expand_inputs, runtime_text  # noqa: E402
from _printed_claims import _definitions  # noqa: E402
from _printed_text import printed_text, usable_macros  # noqa: E402
from _unwritten_rule import left_out_sections, load  # noqa: E402

MAIN_TEXT = ("introduction", "methods", "results", "discussion")
SECTIONS = ("abstract", *MAIN_TEXT)
DOC_DIRS = {
    "manuscript": "01_manuscript",
    "supplementary": "02_supplementary",
    "revision": "03_revision",
}


class Count(NamedTuple):
    """How long a document is; ``sections`` is empty when words are counted."""

    unit: str
    japanese: bool
    sections: dict


def is_japanese(printed):
    """Whether printed text is Japanese: kana, and mostly kana and kanji."""
    letters = "".join(c for c in printed if unicodedata.category(c).startswith("L"))
    cjk = re.findall(f"[{_KANA}{_HAN}]", letters)
    return bool(
        re.search(f"[{_KANA}]", letters)
        and len(cjk) * 2 > len(letters)
        # Not a Chinese text that quotes a Japanese word.
        and language_of(printed) == "ja"
    )


def _read(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def claim_values(project_dir):
    """``{claim id: {style: characters}}`` from the files the compile rendered."""
    shared = Path(project_dir) / "00_shared"
    rendered = _read(shared / "claims_rendered.tex")
    styles = {}
    for key, style, value in re.findall(
        r"(?m)^\\@namedef\{v@claim@([^@{}]+)@(\w+)\}\{(.*)\}\s*$", rendered
    ):
        # \ifx<first use>\hypertarget{..}{value}\else value\fi
        value = value.rsplit(r"\else ", 1)[-1].removesuffix(r"\fi")
        styles.setdefault(key, {})[style] = printed_text(value)
    values = {
        claim: styles.get(key, {})
        for claim, key in re.findall(
            r"(?m)^\\@namedef\{v@claim@id@([^{}]+)\}\{([^{}]*)\}", rendered
        )
    }
    for key, value in re.findall(
        r"(?m)^\\@namedef\{clew@val@([^{}]+)\}\{(.*)\}\s*$",
        _read(shared / "clew_rendered.tex"),
    ):
        values[key] = {**values.get(key, {}), "clew": printed_text(value)}
    return values


def _own_macros(project_dir, doc_dir):
    """The commands the author defined in the shared files and the document."""
    files = [
        file
        for file in sorted((project_dir / "00_shared").rglob("*.tex"))
        if not {"latex_styles", "templates"} & set(file.parts)
        and file.name not in ("claims_rendered.tex", "clew_rendered.tex")
    ]
    files += [doc_dir / "base.tex", *sorted((doc_dir / "contents").glob("*.tex"))]
    text = "\n".join(load().mask_comments(_read(file)) for file in files)
    return usable_macros(_definitions(text)[0])


def limits_of(project_dir, doc_type):
    """The ``limits:`` block of the document's config, ``{}`` without one."""
    path = Path(project_dir) / "config" / f"config_{doc_type}.yaml"
    if not path.is_file():
        return {}
    try:
        import yaml
    except ImportError:
        print(
            f"WARN: Word count: PyYAML is missing, limits.unit in {path.name} was "
            "not read. Fix: pip install pyyaml",
            file=sys.stderr,
        )
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ValueError(f"{path.name} is not valid YAML: {error}") from error
    limits = data.get("limits") if isinstance(data, dict) else None
    return limits if isinstance(limits, dict) else {}


def _printed_sections(project_dir, doc_type, named):
    """``({section: printed text, None without a file}, all of the text)``."""
    doc_dir = project_dir / DOC_DIRS[doc_type]
    before = Path.cwd()
    try:
        # What nobody wrote yet is not printed. (This moves to project_dir.)
        unwritten = {
            (project_dir / section.file).resolve()
            for section in left_out_sections(project_dir, doc_type)
        }
        # "./" in the sources means the project.
        os.chdir(project_dir)
        values = claim_values(project_dir)
        macros = _own_macros(project_dir, doc_dir)
        root = load_confine_rule().confinement_root(project_dir)

        def printed(name):
            file = doc_dir / "contents" / f"{name}.tex"
            if not file.is_file():
                return None
            if file.resolve() in unwritten:
                return ""
            text = expand_inputs(file, root=root)
            text += "\n" + runtime_text(text, doc_dir / "base.tex")
            return printed_text(text, macros, values)

        texts = {name: printed(name) for name in dict.fromkeys((*SECTIONS, *named))}
        whole = "".join(text or "" for text in texts.values())
        if not whole:
            # A document with sections of its own: decide by all of them.
            others = sorted((doc_dir / "contents").glob("*.tex"))
            whole = "".join(printed(f.stem) for f in others if f.stem != "wordcount")
        return texts, whole
    finally:
        os.chdir(before)


def count_document(project_dir, doc_type, limits=None):
    """The unit of a document and, for characters, the count of its sections.

    A file ``contents/<name>.tex`` that ``limits.characters`` names is counted
    beside the five usual sections; a file that is not there gives ``None``.
    ValueError for a ``limits.unit`` that is no unit.
    """
    limits = limits_of(project_dir, doc_type) if limits is None else limits
    wanted = str(limits.get("unit") or "auto").strip().lower()
    if wanted not in ("characters", "words", "auto"):
        raise ValueError(
            f"limits.unit in config_{doc_type}.yaml is {wanted!r}; "
            "use characters, words or auto"
        )
    if wanted == "words":
        return Count("words", False, {})
    named = [
        str(name)
        for name in (limits.get("characters") or {})
        if name != "main_text" and re.fullmatch(r"[\w-]+", str(name))
    ]
    texts, whole = _printed_sections(Path(project_dir).resolve(), doc_type, named)
    japanese = is_japanese(whole)
    if wanted == "auto" and not japanese:
        return Count("words", False, {})
    counts = {k: None if text is None else len(text) for k, text in texts.items()}
    return Count("characters", japanese, counts)


def japanese_line(doc_type, counts, figures):
    r"""The count line of the first page in Japanese, as LaTeX.

    LaTeX itself knows the number of tables (``\scitextabletotal``). A count is
    no result of the paper: ``\noclaim``.
    """

    def number(value):
        return rf"\noclaim{{{value:,}}}"

    n = {name: number(counts[name]) for name in SECTIONS}
    total = number(sum(counts[name] for name in MAIN_TEXT))
    if doc_type == "supplementary":
        return (
            rf"補足図 {number(figures)} 点、補足表 \scitextabletotal{{}} 点、"
            f"補足資料の本文 {total} 文字"
        )
    return (
        rf"図 {number(figures)} 点、表 \scitextabletotal{{}} 点、"
        f"要旨 {n['abstract']} 文字、本文 {total} 文字"
        f"（はじめに {n['introduction']}、方法 {n['methods']}、"
        f"結果 {n['results']}、考察 {n['discussion']}）"
    )


def _old_line_warning(project_dir, doc_type):
    """A sentence when the first page may still call the characters words."""
    relative = f"{DOC_DIRS[doc_type]}/contents/wordcount.tex"
    text = load().mask_comments(_read(Path(project_dir) / relative))
    if r"\scitexcountline" in text or not text.strip():
        return ""
    return (
        f"WARN: Word count: the text is counted in characters, but {relative} is an "
        "older or your own version of the line on the first page and may call them "
        "words. Run `scitex-writer update-project`; a line you wrote yourself stays "
        "as it is, so change its wording there."
    )


def write_counts(folder, project_dir, doc_type, count):
    """The count files of a document counted in characters."""
    folder = Path(folder)
    counts = {name: count.sections.get(name) or 0 for name in SECTIONS}
    files = {f"{name}_count.txt": value for name, value in counts.items()}
    files["imrd_count.txt"] = sum(counts[name] for name in MAIN_TEXT)
    files["unit.txt"] = count.unit
    if count.japanese:
        figures = _read(folder / "figure_count.txt").strip()
        figures = int(figures) if figures.isdecimal() else 0
        # "%": the end of the file is no space.
        files["line.txt"] = japanese_line(doc_type, counts, figures) + "%"
    for name, value in files.items():
        (folder / name).write_text(f"{value}\n", encoding="utf-8")
    warning = _old_line_warning(project_dir, doc_type)
    if warning:
        print(warning, file=sys.stderr)


def main(arguments):
    project_dir, doc_type, *folder = arguments
    try:
        count = count_document(project_dir, doc_type)
    except ValueError as error:
        print(f"ERRO: Word count: {error}", file=sys.stderr)
        return 2
    if folder and count.unit == "characters":
        write_counts(folder[0], project_dir, doc_type, count)
    print(f"unit\t{count.unit}")
    for name, value in count.sections.items():
        print(f"{name}\t{value or 0}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

# EOF
