#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_cli/commands/figures.py

"""figures command group (image files + caption + label)."""

from __future__ import annotations

from pathlib import Path

import click

from .._core import main_group
from .._helpers import (
    _DOC_TYPE,
    _DOC_TYPE_RW,
    _emit_json,
    _say_linked,
    _say_problems,
)

# =========================================================================
# figures group
# =========================================================================


@main_group.group("figures", invoke_without_command=True)
@click.pass_context
def figures_group(ctx):
    """Figure management (image files + caption + label).

    \b
    Example:
        $ scitex-writer figures list
        $ scitex-writer figures add fig01 plot.png "Results plot"
        $ scitex-writer figures archive fig01
    """
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


@figures_group.command("list")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option(
    "-e", "--extensions", default=None, help="Extensions to filter (comma-separated)."
)
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def figures_list(project, extensions, as_json):
    """List all figures registered in the project.

    \b
    Example:
        $ scitex-writer figures list
        $ scitex-writer figures list -e png,pdf --json
    """
    from ... import figures

    exts = extensions.split(",") if extensions else None
    result = figures.list(project, exts)
    if as_json:
        _emit_json(result)
        return 0 if result.get("success") else 1
    if not result["success"]:
        click.echo(f"Error: {result['error']}", err=True)
        return 1
    click.echo(f"# Figures ({result['count']})\n")
    if result["figures"]:
        click.echo("| Name | Format | Caption |")
        click.echo("|------|--------|---------|")
        for f in result["figures"]:
            fmt = Path(f["path"]).suffix
            has_cap = "yes" if f.get("has_caption") else ""
            click.echo(f"| {f['name']} | {fmt} | {has_cap} |")
    _say_problems(result["figures"])
    return 0


@figures_group.command("add")
@click.argument("name")
@click.argument("image")
@click.argument("caption")
@click.option("-l", "--label", default=None, help="LaTeX label (default: fig:<name>).")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option("-t", "--doc-type", type=_DOC_TYPE_RW, default="manuscript")
@click.option(
    "--version",
    default=None,
    help="Replace the figure that has this version (see `figures list --json`).",
)
@click.option("--dry-run", is_flag=True, default=False, help="Print, don't write.")
@click.option("--yes", "-y", is_flag=True, default=False, help="Skip confirmations.")
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def figures_add(
    name, image, caption, label, project, doc_type, version, dry_run, yes, as_json
):
    """Add a figure (image file + caption + label) to the project.

    \b
    Example:
        $ scitex-writer figures add fig01 plot.png "Results plot"
    """
    from ... import figures

    image_path = Path(image)
    if not image_path.exists():
        click.echo(f"Error: Image not found: {image_path}", err=True)
        return 1
    if dry_run:
        if as_json:
            _emit_json({"would_add_figure": name})
        else:
            click.echo(f"Would add figure {name} from {image_path}.")
        return 0
    result = figures.add(
        project, name, str(image_path), caption, label, doc_type, version
    )
    if as_json:
        _emit_json(result)
        return 0 if result.get("success") else 1
    if not result["success"]:
        click.echo(f"Error: {result['error']}", err=True)
        return 1
    click.echo(f"Added figure: {name}")
    click.echo(f"  Image:   {result['image_path']}")
    click.echo(f"  Caption: {result['caption_path']}")
    click.echo(f"  Label:   {result['label']}")
    _say_linked(result)
    if result.get("warning"):
        click.echo(f"Warning: {result['warning']}", err=True)
    return 0


@figures_group.command("render")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option("-t", "--doc-type", type=_DOC_TYPE, default="manuscript")
@click.option(
    "--no-figs", is_flag=True, default=False, help="Skip all image processing."
)
@click.option(
    "--pptx", is_flag=True, default=False, help="Also render .pptx via LibreOffice."
)
@click.option("--crop", is_flag=True, default=False, help="Trim JPG borders.")
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def figures_render(project, doc_type, no_figs, pptx, crop, as_json):
    """Convert every figure source to JPG and gather the floats into FINAL.tex.

    The pure-Python figure engine (port of process_figures.sh): tidies panel ids
    and captions, converts sources through the single Pillow backend, tiles
    multi-panel figures into one composite, links the JPGs into
    jpg_for_compilation, fills a declared-but-missing figure with a placeholder,
    and assembles the compiled FINAL.tex. With no figures it emits a comment-only
    fallback header (never a placeholder float).

    \b
    Example:
        $ scitex-writer figures render
        $ scitex-writer figures render -t supplementary --crop --json
    """
    from ... import figures

    result = figures.render(project, doc_type, no_figs, pptx, crop)
    if as_json:
        _emit_json(result)
        return 0 if result.get("success") else 1
    if not result.get("success"):
        click.echo(f"Error: {result['error']}", err=True)
        return 1
    for warning in result["warnings"]:
        click.echo(f"Warning: {warning}", err=True)
    if result["skipped"]:
        click.echo("Skipped all image processing (--no-figs).")
        return 0
    if result["fallback_header"]:
        click.echo("No figures found: emitted comment-only fallback header.")
        return 0
    click.echo(
        f"Compiled {result['figures_compiled']} "
        f"figure{'' if result['figures_compiled'] == 1 else 's'} "
        f"(captions_created={result['captions_created']}, "
        f"converted={result['converted']}, composed={result['composed']}, "
        f"placeholders={result['placeholders_created']}) "
        f"-> {result['compiled_file']}"
    )
    return 0


@figures_group.command("remove")
@click.argument("name")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option("-t", "--doc-type", type=_DOC_TYPE_RW, default="manuscript")
@click.option("--dry-run", is_flag=True, default=False, help="Print, don't remove.")
@click.option("--yes", "-y", is_flag=True, default=False, help="Skip confirmations.")
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def figures_remove(name, project, doc_type, dry_run, yes, as_json):
    """Permanently delete a figure from the project.

    \b
    Example:
        $ scitex-writer figures remove fig01
    """
    from ... import figures

    if dry_run:
        if as_json:
            _emit_json({"would_remove_figure": name})
        else:
            click.echo(f"Would remove figure {name}.")
        return 0
    if not yes:
        click.echo(f"Refusing to remove figure {name} without --yes/-y.", err=True)
        raise SystemExit(2)
    result = figures.remove(project, name, doc_type)
    if as_json:
        _emit_json(result)
        return 0 if result.get("success") else 1
    if not result["success"]:
        click.echo(f"Error: {result['error']}", err=True)
        return 1
    click.echo(f"Removed: {', '.join(result['removed'])}")
    return 0


@figures_group.command("archive")
@click.argument("name")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option("-t", "--doc-type", type=_DOC_TYPE_RW, default="manuscript")
@click.option("--dry-run", is_flag=True, default=False, help="Print, don't move.")
@click.option("--yes", "-y", is_flag=True, default=False, help="Skip confirmations.")
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def figures_archive(name, project, doc_type, dry_run, yes, as_json):
    """Move a figure to legacy/ instead of deleting it.

    \b
    Example:
        $ scitex-writer figures archive fig01
    """
    from ... import figures

    if dry_run:
        if as_json:
            _emit_json({"would_archive_figure": name})
        else:
            click.echo(f"Would archive figure {name}.")
        return 0
    result = figures.archive(project, name, doc_type)
    if as_json:
        _emit_json(result)
        return 0 if result.get("success") else 1
    if not result["success"]:
        click.echo(f"Error: {result['error']}", err=True)
        return 1
    for entry in result["archived"]:
        click.echo(f"Archived: {entry['from']} -> {entry['to']}")
    return 0


# EOF
