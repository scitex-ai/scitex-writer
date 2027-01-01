#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
r"""The words LaTeX prints by itself ("Table 1", "Abstract"), in the paper's language.

Set right after ``\begin{document}``: babel has put the English ones by then.
"""

import re
from pathlib import Path

#: Written into the copy a translation is built in (``_compile/_language.py``).
LANGUAGE_FILE = ".writer-language"
SENTINEL = "% The words LaTeX prints by itself, in the language of this version"
WORDS = {
    "ja": {
        "figurename": "図",
        "tablename": "表",
        "abstractname": "要旨",
        "refname": "参考文献",
        "bibname": "参考文献",
        "contentsname": "目次",
        "appendixname": "付録",
    }
}

#: elsarticle keeps these two in commands of its own.
CLASS_TITLES = {"ja": {"abstracttitle": "要旨", "keywordtitle": "キーワード"}}


#: The counts under the abstract, when the paper has only the English line.
COUNTED = "./01_manuscript/contents/wordcounts/{}_count.txt"
ENGLISH_COUNT = "{word}{words} for main text"
COUNT_LINE = {
    "ja": (
        "図 \\readwordcount{%(figure)s} 点、表 \\scitextabletotal{} 点、"
        "要旨 \\readwordcount{%(abstract)s} 字、本文 \\readwordcount{%(imrd)s} 字"
        "（はじめに \\readwordcount{%(introduction)s}、方法 \\readwordcount{%(methods)s}、"
        "結果 \\readwordcount{%(results)s}、考察 \\readwordcount{%(discussion)s}）"
    )
    % {
        name: COUNTED.format(name)
        for name in (
            *("figure", "abstract", "imrd", "introduction"),
            *("methods", "results", "discussion"),
        )
    }
}


def _language(workspace: Path) -> str:
    named = workspace / LANGUAGE_FILE
    return named.read_text().strip() if named.is_file() else ""


def count_line(copy: Path) -> None:
    """Put the count line in the copy's language into it, where it is still English.

    ``texcount`` counts the characters of a Japanese text, so they are called so.
    """
    language, line = _language(copy), copy / "01_manuscript/contents/wordcount.tex"
    if language not in COUNT_LINE or line.is_symlink() or not line.is_file():
        return
    if ENGLISH_COUNT in line.read_text(encoding="utf-8", errors="replace"):
        text = f"\\noindent\\small\n{COUNT_LINE[language]}\n\\normalsize\n"
        line.write_text(text, encoding="utf-8")


def label_words(text: str, workspace: Path) -> str:
    """*text* with the label words of the language the workspace names, if any."""
    words = WORDS.get(language := _language(workspace))
    if not words or SENTINEL in text:
        return text
    lines = "".join(f"\\def\\{name}{{{word}}}%\n" for name, word in words.items())
    lines += "".join(
        f"\\ifdefined\\{name}\\{name}{{{word}}}\\fi%\n"
        for name, word in CLASS_TITLES[language].items()
    )
    return re.sub(
        r"(?m)^([ \t]*)\\begin\{document\}",
        lambda m: f"{m.group(0)}\n{SENTINEL}\n{lines}",
        text,
        count=1,
    )


# EOF
