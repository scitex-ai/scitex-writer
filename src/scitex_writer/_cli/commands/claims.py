#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_cli/commands/claims.py

"""claims command group (the CLI of writer_claim_add / writer_claim_list)."""

from __future__ import annotations

import json

import click

from .._core import main_group
from .._helpers import _emit_json

_CLAIM_TYPES = ("statistic", "value", "sentence", "citation", "figure", "table")


@main_group.group("claims", invoke_without_command=True)
@click.pass_context
def claims_group(ctx):
    """Claims registered in the scitex-clew store.

    \b
    Example:
        $ scitex-writer claims add auc value '{"value": 0.91}' \\
            --output-file results/metrics.json --source-keys '{"value": "/auc"}'
        $ scitex-writer claims add conclusion sentence \\
            '{"text": "Hence the effect is robust."}' \\
            --supports auc --supports cite:Smith2020
        $ scitex-writer claims list
        $ scitex-writer claims migrate --dry-run
    """
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


def _json_option(text, name):
    if text is None:
        return None
    try:
        return json.loads(text)
    except ValueError as exc:
        raise click.BadParameter(f"not valid JSON: {exc}", param_hint=name)


@claims_group.command("add")
@click.argument("claim_id")
@click.argument("claim_type", type=click.Choice(_CLAIM_TYPES))
@click.argument("value")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option("--context", default=None, help="What the claim represents.")
@click.option("--session-id", default=None, help="Session that produced it.")
@click.option("--output-file", default=None, help="File that produced it.")
@click.option("--output-hash", default=None, help="SHA-256 of --output-file.")
@click.option("--test", default=None, help="Statistical test name.")
@click.option("--source-keys", default=None, help="JSON: where each field lives.")
@click.option("--tolerance", default=None, help='JSON: {"abs_tol": .., "rel_tol": ..}.')
@click.option("--tex-file", default=None, help="Manuscript file of the claim.")
@click.option("--line-number", type=int, default=None, help="Its line.")
@click.option(
    "--supports",
    "supports",
    multiple=True,
    help="What it rests on (repeatable or comma-separated): a claim id, "
    "cite:<key> or file:<path>. Passed to scitex-clew unchanged.",
)
@click.option("--dry-run", is_flag=True, default=False, help="Print, don't write.")
@click.option("--yes", "-y", is_flag=True, default=False, help="Skip confirmations.")
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def claims_add(
    claim_id,
    claim_type,
    value,
    project,
    context,
    session_id,
    output_file,
    output_hash,
    test,
    source_keys,
    tolerance,
    tex_file,
    line_number,
    supports,
    dry_run,
    yes,
    as_json,
):
    """Register (or update) a claim; VALUE is its JSON value dict.

    \b
    Example:
        $ scitex-writer claims add n value '{"value": 42}'
        $ scitex-writer claims add conclusion sentence '{"text": "..."}' \\
            --supports n,cite:Smith2020
    """
    from ... import claim

    entries = [e.strip() for item in supports for e in item.split(",") if e.strip()]
    if dry_run:
        plan = {
            "dry_run": True,
            "claim_id": claim_id,
            "claim_type": claim_type,
            "value": _json_option(value, "VALUE"),
            "supports": entries,
        }
        if as_json:
            _emit_json(plan)
        else:
            rests = ", ".join(entries) or "-"
            click.echo(f"Would register {claim_id} ({claim_type}); supports: {rests}")
        return 0
    result = claim.add(
        project,
        claim_id,
        claim_type,
        _json_option(value, "VALUE"),
        context=context,
        session_id=session_id,
        output_file=output_file,
        output_hash=output_hash,
        test=test,
        source_keys=_json_option(source_keys, "--source-keys"),
        tolerance=_json_option(tolerance, "--tolerance"),
        tex_file=tex_file,
        line_number=line_number,
        supports=entries or None,
    )
    if as_json:
        _emit_json(result)
        return 0 if result.get("success") else 1
    if not result.get("success"):
        click.echo(f"Error: {result.get('error')}", err=True)
        return 1
    rests = ", ".join(result.get("supports") or []) or "-"
    click.echo(f"Registered {claim_id} ({claim_type}); supports: {rests}")
    return 0


@claims_group.command("list")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def claims_list(project, as_json):
    """List the project's claims.

    \b
    Example:
        $ scitex-writer claims list --json
    """
    from ... import claim

    result = claim.list(project)
    if as_json:
        _emit_json(result)
        return 0 if result.get("success") else 1
    if not result.get("success"):
        click.echo(f"Error: {result.get('error')}", err=True)
        return 1
    click.echo(f"# Claims ({result['count']})\n")
    for row in result["claims"]:
        click.echo(f"- {row['claim_id']} [{row['type']}] {row.get('status') or ''}")
    return 0


@claims_group.command("migrate")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option(
    "--dry-run", is_flag=True, help="Print the action without opening a store."
)
@click.option("--json", "as_json", is_flag=True, help="Emit JSON.")
def claims_migrate(project, dry_run, as_json):
    """Import legacy claims into Clew and keep the original file as a backup.

    \b
    Example:
        $ scitex-writer claims migrate -p ./my-paper
    """
    from ..._mcp.handlers._claim_common import _display
    from ..._mcp.handlers._claim_store import CLAIMS_FILE, sync
    from ..._mcp.utils import resolve_project_path

    try:
        workspace = resolve_project_path(project).resolve()
        if dry_run:
            notices = [
                f"Would migrate any legacy claims from {workspace / CLAIMS_FILE}."
            ]
        else:
            _, notices = sync(workspace, _display, migrate_legacy=True)
        result = {"success": True, "dry_run": dry_run, "notices": notices}
    except Exception as exc:
        result = {"success": False, "error": str(exc)}

    if as_json:
        _emit_json(result)
    elif not result["success"]:
        click.echo(f"Error: {result['error']}", err=True)
    else:
        for notice in result["notices"]:
            click.echo(notice)
    return 0 if result["success"] else 1


# EOF
