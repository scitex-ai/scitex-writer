#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_symbol_text.py
# Purpose: Print Greek letters and mathematical signs typed as plain text, in
#          the full compile and in the page preview, by the same rule.

r"""Greek letters and mathematical signs that an author types as plain text.

LaTeX's own fonts have no Greek letter and no sign such as ``≤`` for text, so
"ρ = −0.52" lost its symbol: pdfLaTeX reports an error and leaves the character
out, XeLaTeX leaves it out with a line in the log. Inside a formula pdfLaTeX
even printed another letter for ``±`` or ``×``.

:func:`prepare_symbols` looks for the characters of :data:`SYMBOLS` in the text
that is printed (the cited references included) and adds
``scripts/tex/symbols.tex`` with one line for each. TeX decides there whether
the font in use lacks the character; one that prints today is left alone. A
paper without such characters is returned as it is, and so is a character the
author has declared (``\newunicodechar``, ``\DeclareUnicodeCharacter``).
"""

import re
from pathlib import Path

from _cjk_text import (
    _BEGIN_DOCUMENT,
    _BIBLIOGRAPHY,
    _CITED,
    _UNPRINTED,
    _entries,
    _fields,
    _project_text,
    visible,
)

SENTINEL = "%% scitex-writer: Greek letters and signs typed as text"


def _commands(text: str) -> dict:
    r"""``{character: command}`` of ``"α \alpha  β \beta"``."""
    words = text.split()
    return dict(zip(words[::2], words[1::2]))


#: What each character is in a formula.
SYMBOLS = {
    **_commands(
        r"""
        α \alpha β \beta γ \gamma δ \delta ε \varepsilon ϵ \epsilon ζ \zeta η \eta
        θ \theta ϑ \vartheta ι \iota κ \kappa λ \lambda μ \mu ν \nu ξ \xi
        ο \mathrm{o} π \pi ρ \rho σ \sigma ς \varsigma τ \tau υ \upsilon
        φ \varphi ϕ \phi χ \chi ψ \psi ω \omega
        Α \mathrm{A} Β \mathrm{B} Γ \Gamma Δ \Delta Ε \mathrm{E} Ζ \mathrm{Z}
        Η \mathrm{H} Θ \Theta Ι \mathrm{I} Κ \mathrm{K} Λ \Lambda Μ \mathrm{M}
        Ν \mathrm{N} Ξ \Xi Ο \mathrm{O} Π \Pi Ρ \mathrm{P} Σ \Sigma Τ \mathrm{T}
        Υ \Upsilon Φ \Phi Χ \mathrm{X} Ψ \Psi Ω \Omega
        ≤ \le ≥ \ge ≠ \ne ≈ \approx ≡ \equiv ∼ \sim ≃ \simeq ≅ \cong ∝ \propto
        ≪ \ll ≫ \gg ≲ \lesssim ≳ \gtrsim ⩽ \leqslant ⩾ \geqslant
        ± \pm ∓ \mp − - × \times ÷ \div ⋅ \cdot · \cdot ∙ \bullet ∗ \ast ∘ \circ
        ⊕ \oplus ⊗ \otimes ∣ \mid ∥ \parallel ‖ \Vert ⊥ \perp ∶ \mathbin{:}
        → \rightarrow ← \leftarrow ↑ \uparrow ↓ \downarrow ↔ \leftrightarrow
        ⇒ \Rightarrow ⇐ \Leftarrow ⇔ \Leftrightarrow ⇌ \rightleftharpoons
        ⟶ \longrightarrow
        ∞ \infty ∂ \partial ∇ \nabla ∑ \sum ∏ \prod √ \surd ∫ \int
        ∈ \in ∉ \notin ⊂ \subset ⊆ \subseteq ⊃ \supset ⊇ \supseteq ∩ \cap ∪ \cup
        ∅ \emptyset ∀ \forall ∃ \exists ¬ \neg ∧ \wedge ∨ \vee ∴ \therefore
        ∵ \because ⟨ \langle ⟩ \rangle ℓ \ell ℝ \mathbb{R} ℏ \hbar
        ✓ \checkmark ★ \bigstar ▲ \blacktriangle △ \triangle ■ \blacksquare
        □ \square ○ \bigcirc ● \bullet
        … \ldots – \hbox{--} — \hbox{---} ‐ \hbox{-} § \S † \dagger ‡ \ddagger
        • \bullet Å \hbox{\AA} ′ {}^{\prime} ″ {}^{\prime\prime} ° {}^{\circ}
        ℃ {}^{\circ}\mathrm{C} ‰ \hbox{\textperthousand}
        ½ {\textstyle\frac{1}{2}} ¼ {\textstyle\frac{1}{4}}
        ¾ {\textstyle\frac{3}{4}} ⅓ {\textstyle\frac{1}{3}}
        ⅔ {\textstyle\frac{2}{3}} ⁻ {}^{-} ₋ {}_{-}
        """
    ),
    **{
        raised: f"{{}}^{{{plain}}}"
        for raised, plain in zip("⁰¹²³⁴⁵⁶⁷⁸⁹⁺ⁿ", "0123456789+n")
    },
    **{
        lowered: f"{{}}_{{{plain}}}"
        for lowered, plain in zip("₀₁₂₃₄₅₆₇₈₉₊", "0123456789+")
    },
    # Two characters for one letter: the micro and the ohm sign, the increment.
    "\u00b5": r"\mu",
    "\u2126": r"\Omega",
    "\u2206": r"\Delta",
    # A narrow space (two widths) and a hyphen that does not break.
    "\u2009": r"\,",
    "\u202f": r"\,",
    "\u2011": r"\hbox{-}",
}

_SYMBOL = re.compile("[" + re.escape("".join(SYMBOLS)) + "]")
_COMMAND = re.compile(r"\\([A-Za-z]+)")
_DECLARED = re.compile(
    r"\\newunicodechar\s*\{?(?P<char>[^\x00-\x7f])"
    r"|\\DeclareUnicodeCharacter\s*\{(?P<code>[0-9A-Fa-f]+)\}"
)


def _cited_text(content: str, root: Path, *, read_text=None) -> str:
    """What the reference list of ``content`` prints from its .bib files."""
    match = _BIBLIOGRAPHY.search(content)
    if not match:
        return ""
    cited = {k.strip() for g in _CITED.findall(visible(content)) for k in g.split(",")}
    values = []
    for name in (n.strip() for n in match.group(2).split(",")):
        path = root / (name if name.endswith(".bib") else f"{name}.bib")
        try:
            bib = _project_text(path, read_text)
        except OSError:
            continue
        for key, start, end in _entries(bib):
            if key in cited or "*" in cited:
                entry = bib[start:end]
                values += [
                    entry[first:last]
                    for field, first, last in _fields(entry)
                    if not _UNPRINTED.match(field)
                ]
    return "\n".join(values)


def _code(char: str) -> str:
    return f"{ord(char):04X}"


def _use(char: str, macro: str = "symuse") -> str:
    r"""The ``\stxw@symuse`` line of ``char``: code, character, needed command."""
    command = SYMBOLS[char]
    first = _COMMAND.search(command)
    needed = first.group(1) if first else "ensuremath"
    return f"\\stxw@{macro}{{{_code(char)}}}{{{char}}}{{{needed}}}{{{command}}}"


def _define(char: str) -> str:
    return f"\\stxw@symdefine{{{_code(char)}}}{{{SYMBOLS[char]}}}"


def _other_cases(chars: str) -> str:
    r"""The other case of ``chars``: ``\MakeUppercase`` may ask for it."""
    others = {c for char in chars for c in (char.upper(), char.lower())}
    return "".join(sorted(c for c in others if c in SYMBOLS and c not in chars))


def _line_outside_braces(text: str, position: int) -> int:
    """The last line start before ``position`` that no open brace encloses."""
    depth, start = 0, 0
    for match in re.finditer(r"\\.|[{}\n]", text[:position], re.DOTALL):
        token = match.group(0)
        depth += (token == "{") - (token == "}")
        if token.endswith("\n") and depth == 0:
            start = match.end()
    return start


def _blanked(content: str) -> str:
    """``content`` with its comments blanked, every character at its place."""
    return re.sub(r"(?<!\\)%.*", lambda m: " " * len(m.group(0)), content)


def prepare_symbols(content: str, root: Path = Path("."), *, read_text=None) -> str:
    r"""``content`` ready to print the :data:`SYMBOLS` typed in it as text.

    ``root`` is the folder ``\bibliography`` names are relative to.
    """
    begin = _BEGIN_DOCUMENT.search(content)
    if begin is None or SENTINEL in content:
        return content
    text = _blanked(content)
    preamble = text[: begin.start()]
    declared = {
        m["char"] or chr(int(m["code"], 16)) for m in _DECLARED.finditer(preamble)
    }
    found = set(_SYMBOL.findall(text)) | set(
        _SYMBOL.findall(_cited_text(content, Path(root), read_text=read_text))
    )
    used = "".join(sorted(found - declared))
    if not used:
        return content

    tex = Path(__file__).resolve().parents[1] / "tex" / "symbols.tex"
    macros = f"{SENTINEL}\n{tex.read_text(encoding='utf-8')}"
    # A title in the preamble is read there: its characters are needed before it.
    early = "".join(sorted(set(_SYMBOL.findall(preamble)) - declared))
    if early:
        position = _line_outside_braces(text, _first_of(early, preamble))
        before = [_define(c) for c in early + _other_cases(early)]
        before += [f"\\stxw@symactivate{{{_code(c)}}}" for c in early]
        macros += _with_at(before)
    else:
        position = begin.start()
    uses = [_use(c, "symother") for c in _other_cases(used)]
    uses += [_use(c) for c in used]
    return (
        content[:position]
        + macros
        + content[position : begin.start()]
        + _with_at([*uses, r"\stxw@symbookmarks"])
        + content[begin.start() :]
    )


def _first_of(chars: str, text: str) -> int:
    return min(text.index(char) for char in chars)


def _with_at(lines: list) -> str:
    r"""``lines`` where ``@`` is a letter, as it was before afterwards."""
    return "\n".join(["\\csname stxw@letter\\endcsname", *lines, "\\stxw@at", ""])


__all__ = ["SENTINEL", "SYMBOLS", "prepare_symbols"]

# EOF
