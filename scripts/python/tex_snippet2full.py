#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# Timestamp: 2026-02-08
# File: scripts/python/tex_snippet2full.py

"""Build a complete LaTeX document from body content with color mode support.

Usage:
    python tex_snippet2full.py --body-file body.tex --output out.tex --color-mode dark
    python tex_snippet2full.py --body-text "\\section{Test}" --output out.tex
    python tex_snippet2full.py --body-file full.tex --output out.tex --complete-document
    python tex_snippet2full.py --body-file body.tex --output out.tex --preamble-file claims.tex
    python tex_snippet2full.py --body-file body.tex --output out.tex --project-root PROJ --document 01_manuscript

A section is written against the full manuscript's preamble, so it may use the
writer's own macros (``\\vclaim``, ``\\readwordcount``, ...). A body-only
snippet gets those macros from ``--preamble-file`` (the project's generated
definitions, e.g. ``00_shared/claims_rendered.tex``) and, for anything still
undefined, from placeholder definitions, so a section preview never fails on
"Undefined control sequence" for a macro the manuscript itself defines.

With ``--project-root`` the snippet gets the preamble a full compile of its
document uses (``<doc>/base.tex`` up to ``\\begin{document}``, inputs inlined,
see ``_project_preamble``), so every writer macro (``\\noclaim``,
``\\clewval``, ...) is defined exactly as in the PDF. When that preamble cannot
be built, the minimal wrapper above is used.
"""

import argparse
import os
import re
import sys
from pathlib import Path

# Dark theme colors from config env vars (DRY with config/*.yaml)
MONACO_BG = os.environ.get("SCITEX_WRITER_DARK_BG", "1E1E1E")
MONACO_FG = os.environ.get("SCITEX_WRITER_DARK_FG", "D4D4D4")
LINK_INTERNAL = os.environ.get("SCITEX_WRITER_DARK_LINK_INTERNAL", "90C695")
LINK_CITATION = os.environ.get("SCITEX_WRITER_DARK_LINK_CITATION", "87CEEB")
LINK_URL = os.environ.get("SCITEX_WRITER_DARK_LINK_URL", "DEB887")

DARK_MODE_COMMANDS = f"""\
% Dark mode styling - matches Monaco/VS Code editor (#{MONACO_BG})
\\definecolor{{MonacoBg}}{{HTML}}{{{MONACO_BG}}}
\\definecolor{{MonacoFg}}{{HTML}}{{{MONACO_FG}}}
\\definecolor{{DarkGreen}}{{HTML}}{{{LINK_INTERNAL}}}
\\definecolor{{DarkCyan}}{{HTML}}{{{LINK_CITATION}}}
\\definecolor{{DarkOrange}}{{HTML}}{{{LINK_URL}}}
\\pagecolor{{MonacoBg}}
\\color{{MonacoFg}}
\\makeatletter
% Header, footnotes and page number are set in LaTeX's default colour, which
% is fixed at \\begin{{document}}: black, when this comes after it.
\\let\\default@color\\current@color
\\@ifpackageloaded{{hyperref}}{{%
  \\hypersetup{{
    colorlinks=true,
    linkcolor=DarkGreen,
    citecolor=DarkCyan,
    urlcolor=DarkOrange,
  }}%
}}{{}}
\\makeatother"""

DOCUMENT_TEMPLATE = """\
\\documentclass[11pt]{{article}}

% Essential packages
\\usepackage[english]{{babel}}
\\usepackage[T1]{{fontenc}}
\\usepackage[utf8]{{inputenc}}
\\usepackage[table,svgnames]{{xcolor}}
\\usepackage{{amsmath, amssymb}}
\\usepackage{{graphicx}}
\\usepackage{{booktabs}}
\\usepackage{{hyperref}}
\\usepackage{{geometry}}
\\geometry{{margin=1in}}
\\usepackage{{pagecolor}}
{preamble}
{engine_macros}

\\begin{{document}}
{color_commands}
{body_content}

\\end{{document}}
"""


#: Placeholders for the writer's own macros, which the full manuscript defines
#: (00_shared/claims_rendered.tex, 00_shared/latex_styles/formatting.tex).
#: \\providecommand: a definition from --preamble-file always wins. The claim
#: placeholder matches the one claims_rendered.tex prints for an unknown id.
ENGINE_MACRO_FALLBACKS = r"""% Writer macros a section may use (placeholders; the manuscript defines them)
\providecommand{\vclaim}[2][]{[\texttt{claim:\detokenize{#2}}]}
\providecommand{\readwordcount}[1]{?}
\providecommand{\readwordcountnoun}[3]{?~#3}
\providecommand{\scitexcountline}[2]{#2}
\providecommand{\scitextabletotal}{?}
\providecommand{\scitextabletotalnoun}[2]{?~#2}
\providecommand{\clewval}[1]{\texttt{[clew:\detokenize{#1}?]}}
\providecommand{\sclaim}[3]{#3}"""


PROJECT_DOCUMENT_TEMPLATE = """\
{preamble}
{engine_macros}

\\begin{{document}}
{color_commands}
{body_content}

\\end{{document}}
"""


#: Environments a journal class may typeset only inside ``frontmatter``
#: (elsarticle keeps them and prints them at ``\end{frontmatter}``).
FRONTMATTER_ENVS = ("abstract", "keyword", "highlights", "graphicalabstract")

_OPENS_FRONTMATTER_ENV = re.compile(
    r"\\begin\{(?:" + "|".join(FRONTMATTER_ENVS) + r")\}"
)
#: A title or an author: printed by ``frontmatter``, else by ``\\maketitle``.
_GIVES_TITLE = re.compile(r"(?m)^[ \t]*\\(?:title|author)\s*[\[{]")

#: Opens/closes ``frontmatter`` only when the document class defines it.
FRONTMATTER_SWITCH = r"""\makeatletter
\@ifundefined{endfrontmatter}{%
  \let\stxwPreviewFrontOpen\relax\let\stxwPreviewFrontClose\relax}{%
  \def\stxwPreviewFrontOpen{\begin{frontmatter}}%
  \def\stxwPreviewFrontClose{\end{frontmatter}}}
\makeatother"""


def _front_matter_switch(gives_title: bool) -> str:
    """:data:`FRONTMATTER_SWITCH`; a title needs ``\\maketitle`` without it."""
    if not gives_title:
        return FRONTMATTER_SWITCH
    return FRONTMATTER_SWITCH.replace(
        r"\let\stxwPreviewFrontClose\relax", r"\let\stxwPreviewFrontClose\maketitle"
    )


def in_frontmatter(body_content: str) -> str:
    r"""Body content placed inside ``frontmatter`` when it needs one.

    A front-matter section (abstract, keywords, ...) is written to sit inside
    the document's ``frontmatter``. Previewed alone in a class that keeps such
    environments for ``\end{frontmatter}`` it produces no page, so the body is
    wrapped: only when it opens one of :data:`FRONTMATTER_ENVS`, does not open
    ``frontmatter`` itself, and (decided by TeX) the class defines it.
    """
    gives_title = bool(_GIVES_TITLE.search(body_content))
    if not gives_title and not _OPENS_FRONTMATTER_ENV.search(body_content):
        return body_content
    if "\\begin{frontmatter}" in body_content:
        return body_content
    return (
        f"{_front_matter_switch(gives_title)}\n\\stxwPreviewFrontOpen\n"
        f"{body_content}\n\\stxwPreviewFrontClose\n"
    )


def wrap_in_project_preamble(
    body_content: str,
    color_mode: str,
    project_root: str,
    document: str,
    *,
    inputs=None,
    observe=None,
) -> str:
    """Wrap body content in the preamble the project's full compile uses.

    Raises ``_project_preamble.PreambleUnavailable`` when it cannot be built.
    """
    from _project_preamble import project_preamble

    return PROJECT_DOCUMENT_TEMPLATE.format(
        preamble=project_preamble(
            Path(project_root),
            document,
            consider=observe or (inputs.consider if inputs is not None else None),
            read_text=inputs.read if inputs is not None else None,
        ),
        engine_macros=ENGINE_MACRO_FALLBACKS,
        color_commands=get_color_commands(color_mode),
        body_content=in_frontmatter(body_content),
    )


def read_preamble_files(paths) -> str:
    """Concatenate ``--preamble-file`` contents (missing files are skipped)."""
    parts = []
    for path in paths or []:
        candidate = Path(path)
        if candidate.is_file():
            parts.append(candidate.read_text(encoding="utf-8"))
    return "\n".join(parts)


def get_color_commands(color_mode: str) -> str:
    """Get LaTeX color commands for the specified mode."""
    if color_mode == "dark":
        return DARK_MODE_COMMANDS
    return ""


def inject_color_into_document(latex_content: str, color_mode: str) -> str:
    """Inject color mode styling into an existing complete LaTeX document."""
    color_commands = get_color_commands(color_mode)
    if not color_commands:
        return latex_content

    pattern = r"(\\begin\{document\})"
    match = re.search(pattern, latex_content)

    if match:
        pos = match.end()
        return latex_content[:pos] + "\n" + color_commands + "\n" + latex_content[pos:]
    return color_commands + "\n" + latex_content


def wrap_body_content(body_content: str, color_mode: str, preamble: str = "") -> str:
    """Wrap body content into a complete LaTeX document."""
    color_commands = get_color_commands(color_mode)
    return DOCUMENT_TEMPLATE.format(
        color_commands=color_commands,
        body_content=body_content,
        preamble=preamble,
        engine_macros=ENGINE_MACRO_FALLBACKS,
    )


def document_text(root: Path, document: str, *, inputs=None) -> str:
    """The title and the sections of ``document``, as far as they can be read."""
    contents = root / document / "contents"
    sources = [root / "00_shared" / "title.tex"]
    sources += (
        inputs.sections(contents)
        if inputs is not None
        else sorted(contents.glob("*.tex"))
    )
    parts = []
    for source in sources:
        try:
            if inputs is not None:
                parts.append(inputs.read(source, errors="replace"))
            else:
                parts.append(source.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
    return "\n".join(parts)


def body_root(args) -> Path:
    """The folder a snippet without a project resolves its files from."""
    return Path(args.output).resolve().parent


def main():
    parser = argparse.ArgumentParser(
        description="Build LaTeX document from body content with color mode."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--body-file", help="File containing LaTeX body content")
    group.add_argument("--body-text", help="Inline LaTeX body content")
    parser.add_argument("--output", required=True, help="Output .tex file path")
    parser.add_argument(
        "--color-mode",
        default="light",
        choices=["light", "dark"],
        help="Color mode (default: light)",
    )
    parser.add_argument(
        "--complete-document",
        action="store_true",
        help="Input is a complete document (inject color only)",
    )
    parser.add_argument(
        "--preamble-file",
        action="append",
        default=[],
        help="LaTeX definitions to load before the body (repeatable; body-only input)",
    )
    parser.add_argument(
        "--project-root",
        help="Writer project whose document preamble wraps the body (body-only input)",
    )
    parser.add_argument(
        "--document",
        default="01_manuscript",
        help="Document directory whose base.tex preamble is used (default: 01_manuscript)",
    )
    parser.add_argument(
        "--stage-preview-inputs", action="store_true", help=argparse.SUPPRESS
    )
    args = parser.parse_args()

    # Read body content
    if args.body_file:
        body_path = Path(args.body_file)
        if not body_path.exists():
            print(f"ERROR: Body file not found: {args.body_file}", file=sys.stderr)
            sys.exit(1)
        content = body_path.read_text(encoding="utf-8")
    else:
        content = args.body_text

    # Build document
    if args.complete_document:
        result = inject_color_into_document(content, args.color_mode)
    else:
        result = None
        if args.project_root:
            from _project_preamble import PreambleUnavailable

            try:
                result = wrap_in_project_preamble(
                    content, args.color_mode, args.project_root, args.document
                )
            except PreambleUnavailable as exc:
                print(f"WARN: project preamble not used: {exc}", file=sys.stderr)
        if result is None:
            result = wrap_body_content(
                content, args.color_mode, read_preamble_files(args.preamble_file)
            )
        # A section uses the writer's macros as the manuscript does, whatever
        # the template version the project's styles were vendored from.
        from _engine_macros import inject_engine_macros

        result = inject_engine_macros(result)

    # Japanese, Chinese or Korean letters, by the rule of the full compile.
    from _cjk_text import CjkNotPossible, prepare_cjk
    from _symbol_text import prepare_symbols

    root = Path(args.project_root) if args.project_root else body_root(args)
    try:
        beside = document_text(root, args.document) if args.project_root else ""
        result = prepare_symbols(prepare_cjk(result, root, beside=beside), root)
    except CjkNotPossible as refusal:
        print(f"CJK-NOT-POSSIBLE: {refusal}", file=sys.stderr)
        sys.exit(1)

    # Write output
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if args.stage_preview_inputs and args.project_root:
        from _preview_runtime import stage_deferred_inputs

        stage_deferred_inputs(result, root, output_path)
    output_path.write_text(result, encoding="utf-8")

    print(f"Document written: {args.output}")


if __name__ == "__main__":
    main()

# EOF
