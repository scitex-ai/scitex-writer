#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_cli/commands/editing.py

"""check-editing: whether somebody is editing a paper on this machine now."""

from __future__ import annotations

import sys
from datetime import datetime

import click

from .._core import main_group
from .._helpers import _emit_json


@main_group.command("check-editing")
@click.argument("folder", type=click.Path(exists=True, file_okay=False))
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def check_editing(folder, as_json):
    """Say whether somebody is editing a paper below FOLDER now.

    For an update of a server: ends with 0 when nobody is, with 1 when somebody
    is, and with 2 when it could not look everywhere. It names no person and no
    paper. A Writer from before "in use" leaves no sign of who is editing.

    \b
    Example:
        $ scitex-writer check-editing /srv/users
        $ scitex-writer check-editing /srv/users --json
    """
    from ..._utils._in_use import all_below

    try:
        holds = all_below(folder)
    except OSError as error:
        reason = error.strerror or type(error).__name__
        click.echo(f"Not known: a folder could not be read ({reason})", err=True)
        sys.exit(2)
    persons = sum(hold.kind == "person" for hold in holds)
    ends_at = max((hold.until for hold in holds), default=None)
    if as_json:
        _emit_json({"editing": len(holds), "persons": persons, "ends_at": ends_at})
    elif holds:
        ends = datetime.fromtimestamp(ends_at).strftime("%H:%M:%S")
        click.echo(
            f"Being edited now: {len(holds)} ({persons} by a person). "
            f"Free at {ends} if nobody goes on."
        )
    else:
        click.echo("Nobody is editing now.")
    sys.exit(1 if holds else 0)


# EOF
