#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_cli/commands/rooms.py

"""remove-old-rooms: what co-editing kept of sections nobody has open any more."""

from __future__ import annotations

import sys

import click

from .._core import main_group
from .._helpers import _emit_json


@main_group.command("remove-old-rooms")
@click.argument("folder", type=click.Path(exists=True, file_okay=False))
@click.option("--dry-run", is_flag=True, default=False, help="Only count them.")
@click.option("--yes", "-y", is_flag=True, default=False, help="Remove them.")
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def remove_old_rooms(folder, dry_run, yes, as_json):
    """Remove what co-editing kept of sections in the papers below FOLDER.

    For a server, once a night. A section written together keeps its text with
    the deleted words, for pages that come back. It goes when nobody opened the
    section for 7 days and the file has every letter of it. The files of the
    paper, and the record of who changed how much, are not touched.

    Ends with 0, with 1 when something could not be read (it stays), and with 2
    when nothing was done. It names no paper.

    \b
    Example:
        $ scitex-writer remove-old-rooms /srv/users --dry-run
        $ scitex-writer remove-old-rooms /srv/users --yes
    """
    if not (yes or dry_run):
        click.echo("Nothing removed. Say --yes, or --dry-run to count only.", err=True)
        sys.exit(2)
    try:
        from ..._together._room import all_in_the_file
        from ..._together._socket import FORGET_AFTER_S
    except ImportError:
        click.echo("Co-editing is not installed here, nothing removed.", err=True)
        sys.exit(2)
    from ..._utils._in_use import papers_with
    from ..._utils._together_files import FOLDER, forget_old

    old = unread = 0
    try:
        for paper in papers_with(FOLDER, folder):
            found, broken = forget_old(
                paper, FORGET_AFTER_S, all_in_the_file, trial=dry_run
            )
            old, unread = old + found, unread + broken
    except OSError as error:
        reason = error.strerror or type(error).__name__
        click.echo(f"A folder could not be read ({reason})", err=True)
        unread += 1
    removed, would = (0, old) if dry_run else (old, 0)
    if as_json:
        _emit_json({"removed": removed, "would_remove": would, "not_read": unread})
    else:
        click.echo(f"{'Would remove' if dry_run else 'Removed'}: {old}. Not read: {unread}.")
    sys.exit(1 if unread else 0)


# EOF
