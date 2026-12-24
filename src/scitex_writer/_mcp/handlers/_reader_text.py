#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_reader_text.py

r"""A LaTeX sentence as a reader sees it in the PDF (plain text).

A sentence claim (``\sclaim``) is stored with the sentence as its text. Its
LaTeX source is not reader text: ``\vclaim{auc}`` prints a value,
``Fig.~\ref{fig:roc}`` prints ``Fig. 2``, ``\cite{Doe2020}`` prints
``[12]``. :func:`reader_text` resolves them, so a reader (the Live Paper
claim pane, a tooltip) sees the sentence the PDF shows:

* ``\vclaim{id}`` / ``\clewval{id}`` -> the claim's value (``values``), else
  ``[id]``;
* ``\ref`` / ``\eqref`` / ``\autoref`` ... -> the printed label (``labels``,
  from the last compile's ``.aux``), else ``[ref]``;
* ``\cite``-family -> ``[<labels>]`` (``citations``), else ``[<key>]``;
* ``~`` -> space; ``\%`` ``\_`` ``\&`` ``\$`` ``\#`` -> the character;
  ``\textbf{x}``-style formatting -> ``x``; simple math symbols -> Unicode;
  any other command is dropped, its braced argument kept.

Pure: :func:`aux_labels` reads an ``.aux`` file; nothing touches the store.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Iterable, Mapping, Optional

#: Shown for a ``\ref`` whose printed label is not known (no compile yet).
REF_PLACEHOLDER = "[ref]"

_VALUE = re.compile(r"\\(?:vclaim(?:\[[^\]]*\])?|clewval)\s*\{([^{}]*)\}")
_REF = re.compile(r"\\(?:[cC]ref|[aA]utoref|eqref|pageref|ref)\*?\s*\{([^{}]*)\}")
_CITE = re.compile(
    r"\\(?:cite[A-Za-z]*|clewcite)\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^{}]*)\}"
)
_ESCAPED = {"%": "%", "_": "_", "&": "&", "$": "$", "#": "#", "{": "{", "}": "}"}
_SYMBOLS = {
    "pm": "±",
    "times": "×",
    "leq": "≤",
    "le": "≤",
    "geq": "≥",
    "ge": "≥",
    "approx": "≈",
    "sim": "~",
    "neq": "≠",
    "ne": "≠",
    "cdot": "·",
    "deg": "°",
    "circ": "°",
    "alpha": "α",
    "beta": "β",
    "gamma": "γ",
    "delta": "δ",
    "Delta": "Δ",
    "mu": "μ",
    "sigma": "σ",
    "chi": "χ",
    "rho": "ρ",
    "eta": "η",
    "tau": "τ",
    "theta": "θ",
    "lambda": "λ",
    "pi": "π",
    "infty": "∞",
    "rightarrow": "→",
    "to": "→",
    "leftarrow": "←",
    "textendash": "–",
    "textemdash": "—",
    "textasciitilde": "~",
    "textbackslash": "",
    "ldots": "…",
    "dots": "…",
    "%": "%",
}
#: Spacing commands that print a space.
_SPACES = {",", ";", ":", " ", "quad", "qquad", "enspace", "thinspace", "xspace"}
_COMMAND = re.compile(r"\\([A-Za-z]+|.)\*?")


def _split(keys: str) -> list:
    return [k.strip() for k in keys.split(",") if k.strip()]


def aux_labels(aux_files: Iterable[Path]) -> tuple:
    r"""``(refs, cites)`` printed labels from ``.aux`` files (the last compile).

    ``\newlabel{fig:roc}{{2}{5}...}`` -> ``refs["fig:roc"] = "2"``;
    ``\bibcite{Doe2020}{12}`` (or natbib's ``{{12}{2020}...}``) ->
    ``cites["Doe2020"] = "12"``. Missing or unreadable files give nothing.
    """
    refs: Dict[str, str] = {}
    cites: Dict[str, str] = {}
    for aux in aux_files:
        try:
            text = Path(aux).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for key, label in re.findall(r"\\newlabel\{([^{}]*)\}\{\{([^{}]*)\}", text):
            refs.setdefault(key, label)
        for key, label in re.findall(r"\\bibcite\{([^{}]*)\}\{\{?([^{}]*)\}", text):
            cites.setdefault(key, label)
    return refs, cites


def _plain(text: str) -> str:
    """LaTeX formatting -> plain characters (no claims, refs or cites left)."""
    out = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "\\":
            match = _COMMAND.match(text, i)
            name = match.group(1)
            i = match.end()
            if name in _ESCAPED:
                out.append(_ESCAPED[name])
            elif name in _SPACES:
                out.append(" ")
            elif name == "\\":
                out.append(" ")
            elif name in _SYMBOLS:
                out.append(_SYMBOLS[name])
                if i < n and text[i : i + 2] == "{}":
                    i += 2
            # any other command: dropped; its {argument} is kept below
        elif ch in "{}$":
            i += 1
        elif ch == "~":
            out.append(" ")
            i += 1
        elif ch in "^_":
            i += 1  # super/subscript marker in math: keep its content
        elif text.startswith("---", i):
            out.append("—")
            i += 3
        elif text.startswith("--", i):
            out.append("–")
            i += 2
        elif text.startswith("``", i) or text.startswith("''", i):
            out.append('"')
            i += 2
        else:
            out.append(ch)
            i += 1
    return " ".join("".join(out).split())


def reader_text(
    sentence: str,
    values: Optional[Mapping[str, str]] = None,
    refs: Optional[Mapping[str, str]] = None,
    cites: Optional[Mapping[str, str]] = None,
) -> str:
    r"""``sentence`` (LaTeX) as plain reader text; see the module docstring.

    ``values`` maps a claim id to its printed value (LaTeX or plain; it is
    converted too). ``refs`` / ``cites`` map a label / cite key to its
    printed label (:func:`aux_labels`).
    """
    values, refs, cites = values or {}, refs or {}, cites or {}

    def value(match):
        cid = match.group(1).strip()
        shown = values.get(cid)
        return _plain(str(shown)) if shown not in (None, "") else f"[{cid}]"

    def ref(match):
        keys = _split(match.group(1))
        return ", ".join(refs.get(k) or REF_PLACEHOLDER for k in keys)

    def cite(match):
        keys = _split(match.group(1))
        return "[" + ", ".join(cites.get(k) or k for k in keys) + "]"

    # Placeholders survive _plain (no backslash, brace or dollar in them).
    resolved = _VALUE.sub(lambda m: _guard(value(m)), sentence)
    resolved = _REF.sub(lambda m: _guard(ref(m)), resolved)
    resolved = _CITE.sub(lambda m: _guard(cite(m)), resolved)
    return _unguard(_plain(resolved))


_GUARD = "\x00"


def _guard(text: str) -> str:
    """Protect resolved text from the formatting pass (``_`` in an id)."""
    return _GUARD + text.encode("utf-8").hex() + _GUARD


def _unguard(text: str) -> str:
    return re.sub(
        _GUARD + r"([0-9a-f]*)" + _GUARD,
        lambda m: bytes.fromhex(m.group(1)).decode("utf-8"),
        text,
    )


__all__ = ["REF_PLACEHOLDER", "aux_labels", "reader_text"]

# EOF
