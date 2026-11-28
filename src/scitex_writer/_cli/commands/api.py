#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_cli/commands/api.py

"""``api`` group — server-side pieces of the writer REST API.

``api serve-compiles`` runs the out-of-process PDF compile worker that serves
``writer.compiles.create`` jobs from a spool directory shared with the web
host. It is meant to run inside a sandbox container (see
``scitex_writer._rest._pool`` and ``docs/05_DESIGN_PUBLIC_COMPILE_POOL.md``).
"""

from __future__ import annotations

import click

from .._core import main_group


@main_group.group("api")
def api_group():
    """Server-side pieces of the writer REST API (/api/v1/writer)."""


@api_group.command("serve-compiles")
@click.option(
    "--spool",
    required=True,
    type=click.Path(file_okay=False),
    help="Spool directory shared with the web host (SCITEX_WRITER_COMPILE_SPOOL).",
)
@click.option(
    "--pool",
    type=click.Choice(["public", "member"]),
    default="public",
    show_default=True,
    help="Which pool to serve (public: anonymous callers; member: keys, paid first).",
)
@click.option("--once", is_flag=True, help="Process at most one job, then exit.")
@click.option(
    "--poll-interval",
    type=float,
    default=1.0,
    show_default=True,
    help="Seconds between queue polls when idle.",
)
def serve_compiles_cmd(spool, pool, once, poll_interval):
    """Run the sandboxed PDF compile worker for one pool.

    Claims queued jobs by atomic rename, compiles each with latexmk in a fresh
    temp dir (no shell escape, paranoid file access, rlimits, wall timeout),
    writes the result back, heartbeats every 5 s, and deletes finished jobs
    after 24 h. Run two processes per pool for two slots.

    \b
    Example:
        $ scitex-writer api serve-compiles --spool /spool --pool public
    """
    from ..._rest._pool import run_worker

    run_worker(spool, pool, once=once, poll=poll_interval)


# EOF
