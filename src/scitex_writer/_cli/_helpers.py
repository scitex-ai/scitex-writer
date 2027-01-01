#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_cli/_helpers.py

"""Pure shared helpers + constants for the scitex-writer CLI.

Moved verbatim from the former `_cli/__init__.py` monolith. These have no
dependency on the root group, so command modules import them freely.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict, is_dataclass

import click

# =========================================================================
# Helpers
# =========================================================================


def _print_help_recursive(ctx: click.Context, _param, value):
    """Eager callback for --help-recursive: walk the whole tree and dump help."""
    if not value or ctx.resilient_parsing:
        return
    cmd = ctx.command
    click.echo(cmd.get_help(ctx))

    def _walk(c, parent_ctx, prefix):
        if isinstance(c, click.Group):
            for name in sorted(c.commands):
                sub = c.commands[name]
                sub_ctx = click.Context(sub, info_name=name, parent=parent_ctx)
                click.echo("\n---\n")
                click.echo(f"Command: {prefix}{name}\n")
                click.echo(sub.get_help(sub_ctx))
                _walk(sub, sub_ctx, f"{prefix}{name} ")

    _walk(cmd, ctx, "")
    ctx.exit(0)


def _emit_json(payload) -> None:
    click.echo(json.dumps(payload, indent=2, default=str, ensure_ascii=False))


def _warn_if_yq_missing() -> None:
    """Give human CLI users the next step when yq is missing."""
    if shutil.which("yq") is None:
        click.echo(
            "Install yq from https://github.com/mikefarah/yq and add it to PATH"
            " before compiling a PDF.",
            err=True,
        )


# =========================================================================
# guidelines constants
# =========================================================================

_GUIDELINE_SECTIONS = ["abstract", "introduction", "methods", "discussion", "proofread"]


# =========================================================================
# compile constants + result printer
# =========================================================================

_ENGINE_CHOICES = click.Choice(["tectonic", "latexmk", "3pass"])


def _print_compile_result(result, as_json) -> int:
    if is_dataclass(result):  # `compile content` answers a CompilationResult
        result = {**asdict(result), "error": result.message}
    if as_json:
        _emit_json(result)
        return 0 if result.get("success") else 1
    if result.get("success"):
        path = result.get("pdf_path") or result.get("output_pdf")
        click.echo(f"PDF: {path}")
        for warning in result.get("warnings") or []:
            marker = "Word count warning:"
            if marker in warning:
                click.echo(f"Warning: {warning.split(marker, 1)[1].strip()}", err=True)
        return 0
    click.echo(f"Error: {result.get('error', 'Unknown error')}", err=True)
    for line in result.get("errors") or []:
        click.echo(f"  {line}", err=True)
    if result.get("log_path"):
        click.echo(f"Log: {result['log_path']}", err=True)
    if result.get("log"):
        click.echo(f"Log: {result['log'][-500:]}", err=True)
    return 1


def _say_linked(added: dict) -> None:
    """One line when the added file is linked: it must stay where it is."""
    if added.get("linked_to"):
        click.echo(f"  Linked, not copied: {added['linked_to']} (keep it there)")


def _say_problems(entries: list) -> None:
    """The links of a list whose file is gone, and what to do."""
    from .._utils._gone_links import WHAT_TO_DO

    for entry in entries:
        if entry.get("problem"):
            click.echo(f"Warning: {entry['problem']}. {WHAT_TO_DO}.", err=True)


# =========================================================================
# tables / figures / checks constants
# =========================================================================

_DOC_TYPE = click.Choice(["manuscript", "supplementary", "revision"])
_DOC_TYPE_RW = click.Choice(["manuscript", "supplementary"])


# EOF
