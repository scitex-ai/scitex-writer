#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_cli/commands/languages.py

"""languages command group: a paper in several languages and its original."""

from __future__ import annotations

import sys

import click

from .._core import main_group
from .._helpers import _emit_json

_PROJECT = click.argument("project", type=click.Path(exists=True, file_okay=False))
_JSON = click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
_SIDES = {
    "language": "changed, not in the original yet",
    "original": "the original went on",
    "both": "both changed",
    "unknown": "never compared",
}


@main_group.group("languages", invoke_without_command=True)
@click.pass_context
def languages_group(ctx):
    """Texts in several languages, and what the original lacks.

    \b
    Example:
        $ scitex-writer languages list-changes ./paper
    """
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


@languages_group.command("list-changes")
@_PROJECT
@click.option(
    "--quiet-for",
    type=float,
    default=0,
    metavar="SECONDS",
    help="Leave out texts saved in the last SECONDS.",
)
@_JSON
def list_changes(project, quiet_for, as_json):
    """List texts of PROJECT that are not in step with the original.

    \b
    Example:
        $ scitex-writer languages list-changes ./paper
        $ scitex-writer languages list-changes ./paper --json
    """
    from ..._mcp.handlers._languages import list_language_changes

    found = list_language_changes(project, quiet_for)
    if as_json:
        _emit_json(found)
    elif not found["success"]:
        click.echo(found["error"], err=True)
    elif not found["waiting"]:
        click.echo("Every text is in step with the original.")
    else:
        for one in found["waiting"]:
            click.echo(f"{one['language']}  {one['path']}  {_SIDES[one['side']]}")
    sys.exit(0 if found["success"] else 1)


@languages_group.command("list-waiting-papers")
@click.argument("folder", type=click.Path(exists=True, file_okay=False))
@click.option(
    "--quiet-for",
    type=float,
    default=120,
    show_default=True,
    metavar="SECONDS",
    help="Leave out texts saved in the last SECONDS.",
)
@_JSON
def list_waiting_papers(folder, quiet_for, as_json):
    """List the papers below FOLDER whose original lacks what people changed.

    For a server that starts an agent for each of them. It names folders and
    how many texts wait, and prints no text. Papers whose original a person
    edits are not listed. Ends with 1 when something could not be read.

    \b
    Example:
        $ scitex-writer languages list-waiting-papers /srv/users --json
    """
    from ..._mcp.handlers._languages import list_waiting_papers as find

    found = find(folder, quiet_for)
    if as_json:
        _emit_json(found)
    elif not found["success"]:
        click.echo(found["error"], err=True)
    else:
        for paper in found["papers"]:
            click.echo(f"{paper['project_dir']}  {paper['texts']}")
        if found["not_read"]:
            click.echo(f"Not read: {found['not_read']}", err=True)
    sys.exit(0 if found["success"] and not found["not_read"] else 1)


@languages_group.command("mark-in-step")
@_PROJECT
@click.argument("language")
@click.argument("path")
@click.option("--version", required=True, help="Of the text, from list-changes.")
@click.option("--original-version", required=True, help="Of the original.")
@click.option("--dry-run", is_flag=True, default=False, help="Change nothing.")
@_JSON
def mark_in_step(project, language, path, version, original_version, dry_run, as_json):
    """Say that PATH in LANGUAGE and the original mean the same now.

    Refused when one of them was changed after these versions.

    \b
    Example:
        $ scitex-writer languages mark-in-step ./paper ja \\
            01_manuscript/contents/methods.tex --version V --original-version W
    """
    from ..._mcp.handlers._languages import mark_language_in_step

    if dry_run:
        click.echo(f"Would mark {path} in {language} as in step.")
        return
    said = mark_language_in_step(project, language, path, version, original_version)
    if as_json:
        _emit_json(said)
    else:
        click.echo("In step." if said["success"] else said["error"], err=not said["success"])
    sys.exit(0 if said["success"] else 1)


# EOF
