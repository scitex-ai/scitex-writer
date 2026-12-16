#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_cli/commands/article.py

"""render-article / validate-article: magazine article bundles -> PDF."""

from __future__ import annotations

import json
from pathlib import Path

import click

from .._core import main_group
from .._helpers import _emit_json


@main_group.command("render-article")
@click.argument("bundle", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--output",
    "-o",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="PDF path (default: <bundle dir>/<bundle stem>.pdf).",
)
@click.option(
    "--source-root",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=None,
    help="Re-hash every claim's source file under this directory; refuse stale ones.",
)
@click.option(
    "--serif-font",
    default=None,
    help="CJK body font family (default: Noto Serif CJK JP).",
)
@click.option(
    "--sans-font",
    default=None,
    help="CJK heading font family (default: Noto Sans CJK JP).",
)
@click.option(
    "--tex-only", is_flag=True, default=False, help="Write the .tex without compiling."
)
@click.option(
    "--timeout", type=int, default=180, show_default=True, help="Compile timeout (s)."
)
@click.option(
    "--dry-run", is_flag=True, default=False, help="Validate only; write nothing."
)
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def render_article(
    bundle,
    output,
    source_root,
    serif_font,
    sans_font,
    tex_only,
    timeout,
    dry_run,
    as_json,
):
    """Typeset an article bundle (scitex-writer.article-bundle/v1) to PDF.

    Writes <stem>.pdf, <stem>.tex, <stem>.pdf-anchors.json and
    <stem>.claims.json. Needs latexmk + XeLaTeX and the Noto CJK JP fonts.

    \b
    Example:
        $ scitex-writer render-article article.json
        $ scitex-writer render-article article.json -o out/2027-01.pdf --source-root ~/proj/seri
        $ scitex-writer render-article article.json --tex-only
    """
    from ...magazine import render_article as _render
    from ...magazine import validate_bundle

    if dry_run:
        problems = validate_bundle(
            json.loads(bundle.read_text(encoding="utf-8")), bundle.parent
        )
        payload = {"valid": not problems, "problems": problems}
        if as_json:
            _emit_json(payload)
        else:
            click.echo("Bundle is valid." if not problems else "\n".join(problems))
        raise SystemExit(0 if not problems else 1)
    fonts = {k: v for k, v in (("serif", serif_font), ("sans", sans_font)) if v}
    result = _render(
        bundle,
        output,
        source_root=source_root,
        fonts=fonts or None,
        tex_only=tex_only,
        timeout=timeout,
    )
    if as_json:
        _emit_json(result)
    elif result["success"]:
        click.echo(result["pdf"] or result["tex"])
    else:
        click.echo(f"Error ({result.get('error_kind')}): {result['message']}", err=True)
    raise SystemExit(0 if result["success"] else 1)


# EOF
