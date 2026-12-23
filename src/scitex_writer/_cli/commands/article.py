#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_cli/commands/article.py

"""render-article / list-article-profiles: article bundles -> PDF."""

from __future__ import annotations

import json
from pathlib import Path

import click

from .._core import main_group
from .._helpers import _emit_json

_PROFILE_HELP = (
    "Layout profile: a name (project > user > built-in: paper, magazine) or a "
    "YAML path. Default: the bundle's `profile`, else `article_profile` in "
    ".scitex/writer/config.yaml (project, then user), else "
    "$SCITEX_WRITER_ARTICLE_PROFILE, else paper."
)


@main_group.command("render-article")
@click.argument("bundle", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--output",
    "-o",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="PDF path (default: <bundle dir>/<bundle stem>.pdf).",
)
@click.option("--profile", "-p", default=None, help=_PROFILE_HELP)
@click.option(
    "--project-root",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=None,
    help="Project whose .scitex/writer/ profiles and config win (default: the "
    "git repository holding the bundle).",
)
@click.option(
    "--source-root",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=None,
    help="Re-hash every claim's source file under this directory; refuse stale ones.",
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
    profile,
    project_root,
    source_root,
    tex_only,
    timeout,
    dry_run,
    as_json,
):
    """Typeset an article bundle (scitex-writer.article-bundle/v1) to PDF.

    Writes <stem>.pdf, <stem>.tex, <stem>.pdf-anchors.json and
    <stem>.claims.json. Needs latexmk + XeLaTeX and the profile's fonts.

    \b
    Example:
        $ scitex-writer render-article article.json
        $ scitex-writer render-article article.json --profile magazine
        $ scitex-writer render-article article.json -o out/2027-01.pdf --source-root ~/proj/report
        $ scitex-writer render-article article.json --tex-only
    """
    from ...article import render, validate_bundle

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
    result = render(
        bundle,
        output,
        profile=profile,
        project_root=project_root,
        source_root=source_root,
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


@main_group.command("list-article-profiles")
@click.option(
    "--project-root",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=None,
    help="Project whose .scitex/writer/profiles are listed first (default: the "
    "git repository holding the working directory).",
)
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def list_article_profiles(project_root, as_json):
    """List the layout profiles render-article can use, and which one is default.

    \b
    Example:
        $ scitex-writer list-article-profiles
        $ scitex-writer list-article-profiles --project-root ~/proj/report --json
    """
    from ...article import list_profiles
    from ...article._profile import selected_profile_name

    profiles = list_profiles(project_root, start=Path.cwd())
    default = selected_profile_name(project_root=project_root, start=Path.cwd())
    if as_json:
        _emit_json({"default": default, "profiles": profiles})
        return
    for item in profiles:
        mark = "*" if item["name"] == default else " "
        click.echo(
            f"{mark} {item['name']:<16} {item['scope']:<8} {item['description']}"
        )


# EOF
