#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/article/_tex.py

"""Article bundle + layout profile -> one self-contained XeLaTeX document.

The bundle gives the content, the resolved layout profile (``_profile``) the
class options and settings of ``templates/scitex-article.cls``. The class is
embedded with ``filecontents*`` so the ``.tex`` written beside the PDF
rebuilds on its own (``latexmk -pdfxe article.tex`` next to ``figures/``).
Pure: no file is read except the shipped class.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from ._bundle import CLAIM_VALUE, FLOAT_LINE

CLASS_NAME = "scitex-article"
CLASS_PATH = Path(__file__).parent / "templates" / f"{CLASS_NAME}.cls"

_SEPARATOR = {"ja": "・", "en": ", "}

_SPECIALS = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}
_ESCAPE = str.maketrans(_SPECIALS)


def escape(text: str) -> str:
    """Plain text -> LaTeX (every special character escaped)."""
    return str(text).translate(_ESCAPE)


def escape_path(text: str) -> str:
    """A file path, breakable after every ``/``."""
    return escape(text).replace("/", r"/\allowbreak{}")


@dataclass
class _Context:
    claims: dict
    tables: dict
    figures: dict
    lang: str
    full_width: bool = True
    figure_files: dict = field(default_factory=dict)  # figure id -> staged name


# -------------------------------------------------------------------------
# Inline markdown
# -------------------------------------------------------------------------

_INLINE = re.compile(
    r"(?P<value>\{\{claim:(?P<vid>[A-Za-z][A-Za-z0-9_-]*)\}\})"
    r"|(?P<ref>\[(?P<rid>[A-Za-z][A-Za-z0-9_-]*)\](?!\())"
    r"|(?P<bold>\*\*(?P<btext>.+?)\*\*)"
)


def claim_text(claim: dict, *, with_unit: bool = True) -> str:
    shown = claim.get("display", str(claim["value"]))
    return shown + (claim.get("unit", "") if with_unit else "")


def inline(text: str, ctx: _Context) -> str:
    """One line of the markdown subset -> LaTeX."""
    out, pos = [], 0
    for match in _INLINE.finditer(text):
        if match["ref"] and match["rid"] not in ctx.claims:
            continue  # an ordinary bracketed word, not a claim marker
        out.append(escape(text[pos : match.start()]))
        if match["value"]:
            claim = ctx.claims[match["vid"]]
            out.append(rf"\stxclaim{{{match['vid']}}}{{{escape(claim_text(claim))}}}")
        elif match["ref"]:
            out.append(rf"\stxclaimref{{{match['rid']}}}")
        else:
            out.append(rf"\textbf{{{inline(match['btext'], ctx)}}}")
        pos = match.end()
    out.append(escape(text[pos:]))
    return "".join(out)


# -------------------------------------------------------------------------
# Block markdown
# -------------------------------------------------------------------------

_HEADING = re.compile(r"^(#{1,4})\s+(.*)$")
_BULLET = re.compile(r"^\s*[-*]\s+(.*)$")
_NUMBERED = re.compile(r"^\s*\d+[.)]\s+(.*)$")


def blocks(markdown: str, ctx: _Context) -> str:
    """A section body (markdown subset) -> LaTeX paragraphs, lists and floats."""
    out: list[str] = []
    paragraph: list[str] = []
    items: list[str] = []
    list_env = ""

    def flush_paragraph():
        if paragraph:
            out.append("\n".join(inline(line, ctx) for line in paragraph) + "\n")
            paragraph.clear()

    def flush_list():
        nonlocal list_env
        if items:
            body = "\n".join(rf"  \item {inline(i, ctx)}" for i in items)
            out.append(
                f"\\begin{{{list_env}}}[nosep,leftmargin=1.5em]\n{body}\n\\end{{{list_env}}}\n"
            )
            items.clear()
        list_env = ""

    for raw in markdown.splitlines():
        line = raw.strip()
        floating = FLOAT_LINE.match(line)
        heading = _HEADING.match(line)
        bullet = _BULLET.match(raw)
        numbered = _NUMBERED.match(raw)
        if not line:
            flush_paragraph()
            flush_list()
        elif floating:
            flush_paragraph()
            flush_list()
            kind, float_id = floating.groups()
            out.append(
                table_tex(ctx.tables[float_id], ctx)
                if kind == "table"
                else figure_tex(ctx.figures[float_id], ctx)
            )
        elif heading:
            flush_paragraph()
            flush_list()
            out.append(rf"\subsection*{{{inline(heading.group(2), ctx)}}}" + "\n")
        elif bullet or numbered:
            flush_paragraph()
            env = "itemize" if bullet else "enumerate"
            if list_env and list_env != env:
                flush_list()
            list_env = env
            items.append((bullet or numbered).group(1))
        elif items:
            items[-1] += " " + line  # continuation of a list item
        else:
            paragraph.append(line)
    flush_paragraph()
    flush_list()
    return "\n".join(out)


# -------------------------------------------------------------------------
# Floats
# -------------------------------------------------------------------------

#: Full-width floats: bottom of the page they are called on when they fit
#: (stfloats), else the bottom of a later page -- standard LaTeX would always
#: defer them to the next page, leaving a short article's first page bare.
SPAN_PLACEMENT = "!b"
COLUMN_PLACEMENT = "htbp"


def _source_lines(item: dict, ctx: _Context) -> str:
    lines = ""
    if item.get("source"):
        lines += rf"\stxarticlesource{{{inline(item['source'], ctx)}}}" + "\n"
    if item.get("note"):
        lines += rf"\stxarticlenote{{{inline(item['note'], ctx)}}}" + "\n"
    return lines


def _cell(cell, ctx: _Context) -> str:
    if cell is None:
        return ""
    if isinstance(cell, dict):
        if "claim" in cell:
            claim = ctx.claims[cell["claim"]]
            text = cell.get("text", claim_text(claim, with_unit=False))
            return rf"\stxclaim{{{cell['claim']}}}{{{escape(text)}}}"
        return inline(cell["text"], ctx)
    if isinstance(cell, float) and cell.is_integer():
        cell = int(cell)
    return inline(str(cell), ctx)


def _spans(item: dict, default: str, ctx: _Context) -> bool:
    """Does the float span the page? Only if asked and the profile allows it."""
    return item.get("span", default) == "full" and ctx.full_width


def table_tex(table: dict, ctx: _Context) -> str:
    full = _spans(table, "full", ctx)
    env = "table*" if full else "table"
    width = r"\textwidth" if full else r"\columnwidth"
    placement = SPAN_PLACEMENT if full else COLUMN_PLACEMENT
    spec = "".join(
        f"L{{{c['width']}}}" if c.get("width") else c.get("align", "l")
        for c in table["columns"]
    )
    header = " & ".join(
        rf"\textbf{{{inline(c['label'], ctx)}}}" for c in table["columns"]
    )
    rows = "\n".join(
        " & ".join(_cell(cell, ctx) for cell in row) + r" \\" for row in table["rows"]
    )
    return (
        f"\\begin{{{env}}}[{placement}]\n"
        rf"\caption{{{inline(table['caption'], ctx)}}}\label{{tab:{table['id']}}}"
        + "\n"
        r"\sffamily\small" + "\n"
        rf"\begin{{tabular*}}{{{width}}}{{@{{\extracolsep{{\fill}}}}{spec}@{{}}}}"
        + "\n"
        r"\toprule" + "\n"
        f"{header} \\\\\n"
        r"\midrule" + "\n"
        f"{rows}\n"
        r"\bottomrule" + "\n"
        r"\end{tabular*}" + "\n"
        f"{_source_lines(table, ctx)}"
        f"\\end{{{env}}}\n"
    )


def figure_tex(figure: dict, ctx: _Context) -> str:
    full = _spans(figure, "column", ctx)
    env = "figure*" if full else "figure"
    width = r"\textwidth" if full else r"\columnwidth"
    placement = SPAN_PLACEMENT if full else COLUMN_PLACEMENT
    fraction = figure.get("width", 1)
    return (
        f"\\begin{{{env}}}[{placement}]\n"
        r"\centering" + "\n"
        rf"\includegraphics[width={fraction:g}{width}]{{figures/{ctx.figure_files[figure['id']]}}}"
        + "\n"
        rf"\caption{{{inline(figure['caption'], ctx)}}}\label{{fig:{figure['id']}}}"
        + "\n"
        f"{_source_lines(figure, ctx)}"
        f"\\end{{{env}}}\n"
    )


# -------------------------------------------------------------------------
# Document
# -------------------------------------------------------------------------

_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def format_date(date: str, lang: str) -> str:
    parts = [int(p) for p in date.split("-")]
    if lang == "ja":
        return f"{parts[0]}年{parts[1]}月" + (
            f"{parts[2]}日" if len(parts) == 3 else ""
        )
    return (
        f"{parts[2]} " if len(parts) == 3 else ""
    ) + f"{_MONTHS[parts[1] - 1]} {parts[0]}"


def _authors(bundle: dict) -> str:
    names = []
    for author in bundle.get("authors", []):
        bits = [escape(author[k]) for k in ("org", "role", "name") if author.get(k)]
        names.append(r"\ ".join(bits))
    return r"\quad ".join(names)


def _location_part(key: str, value) -> str:
    if isinstance(value, dict):
        value = ", ".join(f"{k}={v}" for k, v in value.items())
    return f"{key} {value}"


def _claims_list(bundle: dict, ctx: _Context, title: str) -> str:
    sep = _SEPARATOR[ctx.lang]
    lines = [rf"\begin{{stxarticleclaims}}{{{escape(title)}}}"]
    for claim in bundle.get("claims", []):
        source = claim["source"]
        where = sep.join(_location_part(k, v) for k, v in source["location"].items())
        described = " ".join(
            bit for bit in (claim.get("label", ""), claim_text(claim)) if bit
        )
        origin = "".join(
            f"{escape(source[k])}{sep}" for k in ("publisher", "title") if source.get(k)
        )
        lines.append(
            rf"\stxarticleclaim{{{claim['id']}}}{{{escape(described)}"
            rf"\newline {origin}\texttt{{{escape_path(source['file'])}}}"
            rf"{escape(sep + where)}{sep}SHA-256 \texttt{{{source['sha256'][:12]}}}}}"
        )
    lines.append(r"\end{stxarticleclaims}")
    return "\n".join(lines) + "\n"


def figure_file_names(bundle: dict) -> dict:
    """figure id -> the name it is staged under (``figures/<name>``)."""
    return {
        figure["id"]: f"fig-{i:02d}{Path(figure['file']).suffix.lower()}"
        for i, figure in enumerate(bundle.get("figures", []), 1)
    }


def _header_text(template: str, fields: dict) -> str:
    """A running-header template: ``{publication}`` etc. filled, text escaped."""
    out, pos = [], 0
    for match in re.finditer(r"\{(publication|issue|date|title|page)\}", template):
        out.append(escape(template[pos : match.start()]))
        out.append(fields[match.group(1)])
        pos = match.end()
    out.append(escape(template[pos:]))
    return "".join(out)


def preamble(bundle: dict, profile: dict, ctx: _Context) -> list[str]:
    """Class options + the profile's settings + the bundle's metadata."""
    lang = ctx.lang
    page = profile["page"]
    margins = page["margins"]
    columns = "twocolumn" if page["columns"] == 2 else "onecolumn"
    labels = profile["labels"][lang]
    header = profile["running_header"]
    issue = bundle["issue"]
    fields = {
        "publication": escape(issue["publication"]),
        "issue": escape(issue["number"]),
        "date": escape(format_date(issue["date"], lang)),
        "title": inline(bundle["title"], ctx),
        "page": r"\thepage",
    }
    lines = [
        rf"\documentclass[{page['paper']},{page['font_size']},{columns}]{{{CLASS_NAME}}}",
        rf"\geometry{{top={margins['top']},bottom={margins['bottom']},left={margins['left']},"
        rf"right={margins['right']},columnsep={page['column_sep']},headheight=14pt,"
        r"headsep=6mm,footskip=10mm}",
        rf"\stxarticlefonts{{{profile['fonts']['serif']}}}{{{profile['fonts']['sans']}}}",
        rf"\stxarticleaccent{{{profile['accent_color']}}}",
        rf"\stxarticleheadings{{{str(profile['headings']['numbered']).lower()}}}"
        rf"{{{str(profile['headings']['rule']).lower()}}}",
        rf"\stxarticlelabels{{{escape(labels['figure'])}}}{{{escape(labels['table'])}}}"
        rf"{{{escape(labels['source'])}}}{{{escape(labels['note'])}}}",
        rf"\stxarticleclaimmarks{{{profile['citations']['marks']}}}",
        (
            rf"\stxarticleheader{{{_header_text(header['left'], fields)}}}"
            rf"{{{_header_text(header['right'], fields)}}}{{{_header_text(header['footer'], fields)}}}"
            if header["enabled"]
            else r"\stxarticlenoheader"
        ),
        rf"\stxarticletitle{{{fields['title']}}}",
    ]
    for key in ("subtitle", "category"):
        if bundle.get(key):
            lines.append(rf"\stxarticle{key}{{{inline(bundle[key], ctx)}}}")
    if bundle.get("authors"):
        lines.append(rf"\stxarticleauthors{{{_authors(bundle)}}}")
    return lines


def build_tex(bundle: dict, profile: dict) -> str:
    """The complete XeLaTeX document for a validated bundle and a resolved profile."""
    lang = bundle.get("lang", "ja")
    ctx = _Context(
        claims={c["id"]: c for c in bundle.get("claims", [])},
        tables={t["id"]: t for t in bundle.get("tables", [])},
        figures={f["id"]: f for f in bundle.get("figures", [])},
        lang=lang,
        full_width=profile["floats"]["full_width"] and profile["page"]["columns"] == 2,
        figure_files=figure_file_names(bundle),
    )
    cls = CLASS_PATH.read_text(encoding="utf-8")
    parts = [
        "% Generated by scitex-writer render-article from an article bundle\n"
        f"% ({bundle['schema']}) with layout profile {profile.get('name', '?')!s}.\n"
        "% Rebuild: latexmk -pdfxe <this file>.\n",
        f"\\begin{{filecontents*}}[overwrite]{{{CLASS_NAME}.cls}}\n"
        + cls
        + "\\end{filecontents*}\n",
        "\n".join(preamble(bundle, profile, ctx)) + "\n",
    ]
    lead = " ".join(
        inline(line.strip(), ctx)
        for line in bundle.get("lead", "").splitlines()
        if line.strip()
    )
    parts.append("\\begin{document}\n" + rf"\stxarticlemaketitle{{{lead}}}" + "\n\n")

    placed = set()
    for section in bundle["sections"]:
        parts.append(rf"\section{{{inline(section['heading'], ctx)}}}" + "\n")
        parts.append(blocks(section["body"], ctx) + "\n")
        placed |= {
            m.group(2)
            for m in map(FLOAT_LINE.match, map(str.strip, section["body"].splitlines()))
            if m
        }
    for table in bundle.get("tables", []):
        if table["id"] not in placed:
            parts.append(table_tex(table, ctx))
    for figure in bundle.get("figures", []):
        if figure["id"] not in placed:
            parts.append(figure_tex(figure, ctx))
    if bundle.get("claims") and profile["citations"]["list"]:
        parts.append(_claims_list(bundle, ctx, profile["labels"][lang]["claims"]))
    parts.append("\\end{document}\n")
    return "".join(parts)


__all__ = ["CLAIM_VALUE", "build_tex", "escape", "figure_file_names", "format_date"]

# EOF
