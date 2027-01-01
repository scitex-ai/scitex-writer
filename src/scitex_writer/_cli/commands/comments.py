#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_cli/commands/comments.py

"""comments: an agent reads and answers the comments of a paper on a site."""

from __future__ import annotations

import sys

import click

from ... import comments as _comments
from .._core import main_group
from .sections import _done


@main_group.group("comments")
def comments():
    """Read and answer the comments of a paper on a site.

    ADDRESS is the one a browser shows for the paper. The key of the account you
    work for stands in SCITEX_WRITER_KEY. It is never an argument: others on the
    machine see those.
    """


@comments.command("read")
@click.argument("address")
@click.option("--all", "done", is_flag=True, default=False, help="Those that are done too.")
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def read_comments(address, done, as_json):
    """Print the open comments with their answers, the oldest first.

    \b
    Example:
        $ scitex-writer comments read "https://site/apps/writer/?project=me/paper"
    """
    _done(_comments.read(address, done), as_json, _printed)


@comments.command("answer")
@click.argument("address")
@click.argument("comment")
@click.argument("words")
@click.option("--done", is_flag=True, default=False, help="Say too that it is dealt with.")
@click.option("--dry-run", is_flag=True, default=False, help="Look for the comment, and say nothing.")
@click.option("--yes", "-y", is_flag=True, default=False, help="Say it.")
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def answer_comment(address, comment, words, done, dry_run, yes, as_json):
    """Answer the comment with the id COMMENT; all who open the paper see it.

    It ends with 0 when the answer stands with the paper, with 1 and the reason
    otherwise, and with 2 without --yes.

    \b
    Example:
        $ scitex-writer comments answer "https://site/apps/writer/?project=me/paper" 5f0c "Added n = 12." --done --yes
    """
    if not (yes or dry_run):
        click.echo("Nothing said. Say --yes, or --dry-run to look for the comment.", err=True)
        sys.exit(2)
    said = "It could be answered.\n" if dry_run else "Answered.\n"
    result = _comments.answer(address, comment, words, done, dry_run)
    _done(result, as_json, lambda _result: said)


def _printed(result) -> str:
    lines = []
    for one in result["comments"]:
        state = ", done" if one["status"] == "addressed" else ""
        lines.append(f"{one['id']}  {one['paper']} p. {one['page']}  {one['name']}{state}")
        lines.append(f"    {one['text']}")
        lines += [f"    > {said['name']}: {said['text']}" for said in one.get("answers", [])]
    return "\n".join(lines or ["No open comments."]) + "\n"


# EOF
