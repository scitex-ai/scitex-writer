#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_cli/commands/sections.py

"""sections: an agent reads and writes a section while people write in it."""

from __future__ import annotations

import sys

import click

from ... import sections as _sections
from .._core import main_group
from .._helpers import _emit_json


@main_group.group("sections")
def sections():
    """Read and write a section of a paper on a site, together with people.

    ADDRESS is the one a browser shows for the paper, SECTION the file in it.
    The key of the account you write for stands in SCITEX_WRITER_KEY. It is
    never an argument: others on the machine see those.
    """


def _done(result, as_json, said):
    if as_json:
        _emit_json(result)
    elif result["success"]:
        click.echo(said(result), nl=False)
    else:
        click.echo(f"Not done: {result['error']}.", err=True)
    sys.exit(0 if result["success"] else 1)


@sections.command("read")
@click.argument("address")
@click.argument("section")
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def read_section(address, section, as_json):
    """Print the text as all who write in it have it now.

    \b
    Example:
        $ scitex-writer sections read "https://site/apps/writer/?project=me/paper" 01_manuscript/contents/methods.tex
    """
    result = _sections.read(address, section)
    _done(result, as_json, lambda result: result["content"])


@sections.command("write")
@click.argument("address")
@click.argument("section")
@click.argument("words")
@click.option("--after", default="", help="Write behind these words.")
@click.option("--instead-of", default="", help="Write in the place of these words.")
@click.option("--stay", type=float, default=0, help="Leave the cursor there for so many seconds more.")
@click.option("--dry-run", is_flag=True, default=False, help="Look for the place, and write nothing.")
@click.option("--yes", "-y", is_flag=True, default=False, help="Write them.")
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def write_section(address, section, words, after, instead_of, stay, dry_run, yes, as_json):
    """Type WORDS into a section, seen by all who have it open.

    Without --after and --instead-of they come at the end. The words named there
    must be in the section exactly once. It ends with 0 when the site has said
    that the text is in the file, with 1 and the reason otherwise, and with 2
    without --yes: others see the words at once.

    \b
    Example:
        $ scitex-writer sections write "https://site/apps/writer/?project=me/paper" 01_manuscript/contents/methods.tex " (n = 12)" --after "We measured mice" --yes
    """
    if not (yes or dry_run):
        click.echo("Nothing written. Say --yes, or --dry-run to look for the place.", err=True)
        sys.exit(2)
    result = _sections.write(address, section, words, after, instead_of, stay, dry_run)
    said = "It could be written there.\n" if dry_run else "Written, and saved.\n"
    _done(result, as_json, lambda _result: said)


@sections.command("propose")
@click.argument("address")
@click.argument("section")
@click.argument("instead_of")
@click.argument("words")
@click.option("--dry-run", is_flag=True, default=False, help="Say what would be proposed, and send nothing.")
@click.option("--yes", "-y", is_flag=True, default=False, help="Propose it.")
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def propose_change(address, section, instead_of, words, dry_run, yes, as_json):
    """Propose WORDS in the place of INSTEAD_OF; a person takes them or not.

    The text stays as it is. Who has the section open sees the change in colour.
    INSTEAD_OF must be in the section exactly once. Propose one sentence or
    paragraph at a time: each is taken or left by itself.

    \b
    Example:
        $ scitex-writer sections propose "https://site/apps/writer/?project=me/paper" 01_manuscript/contents/methods.tex "We measured mice." "We measured mice at rest." --yes
    """
    if dry_run:
        _done({"success": True, "section": section, "instead_of": instead_of, "words": words}, as_json,
              lambda _result: f"Would propose, in {section}:\n- {instead_of}\n+ {words}\n")
    if not yes:
        click.echo("Nothing proposed. Say --yes, or --dry-run to see what would be.", err=True)
        sys.exit(2)
    result = _sections.propose(address, section, instead_of, words)
    _done(result, as_json, lambda _result: "Proposed. A person decides.\n")


# EOF
