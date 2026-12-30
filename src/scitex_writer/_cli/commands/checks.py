#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_cli/commands/checks.py

"""Fast pre-compile check commands (flat verb-noun per §1)."""

from __future__ import annotations

import click

from .._core import main_group
from .._helpers import _DOC_TYPE, _emit_json

# =========================================================================
# check-limits / check-references  (fast pre-compile checks; flat verb-noun
# per §1 — top-level commands are verb-noun, e.g. compile-manuscript)
# =========================================================================


@main_group.command("check-limits")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option("-t", "--doc-type", type=_DOC_TYPE, default="manuscript")
@click.option(
    "--strict",
    is_flag=True,
    default=False,
    help="Treat over-limit sections as errors (non-zero exit).",
)
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def check_limits_cmd(project, doc_type, strict, as_json):
    """Check section length limits + reference cap against config ``limits:``.

    Reads the ``limits:`` block from config/config_<doc-type>.yaml and compares
    it to the length of the text + unique \\cite keys. A Japanese text is
    counted in characters (limits.characters), any other in words
    (limits.words); every line names the unit. Over-limit warns by
    default; --strict (or limits.strict) makes it a non-zero-exit error. This
    is the same check the compiler runs as a fast pre-flight gate.

    \b
    Example:
        $ scitex-writer check-limits
        $ scitex-writer check-limits -t supplementary --strict
        $ scitex-writer check-limits --json
    """
    from ... import checks

    result = checks.limits(project, doc_type=doc_type, strict=strict)
    if as_json:
        _emit_json(result)
        return 0 if result.get("success") else 1
    out = (result.get("stdout") or "").rstrip()
    if out:
        click.echo(out)
    err = (result.get("stderr") or "").rstrip()
    if err:
        click.echo(err, err=True)
    return result.get("exit_code", 0)


@main_group.command("check-overflow")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option("-t", "--doc-type", type=_DOC_TYPE, default="manuscript")
@click.option(
    "--strict",
    is_flag=True,
    default=False,
    help="Treat overflow as errors (non-zero exit).",
)
@click.option(
    "--max-pt",
    type=float,
    default=None,
    help="Ignore boxes overflowing by <= this many pt (default 5; overrides config).",
)
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def check_overflow_cmd(project, doc_type, strict, max_pt, as_json):
    """Detect off-page content (wide tables/figures, over-tall pages) from the .log.

    Parses the LaTeX log from the last compile for ``Overfull \\hbox`` / ``\\vbox``
    boxes -- a table that is not shown entirely appears as a large hbox. Boxes
    overflowing by <= overflow.max_pt are cosmetic; larger ones warn (or error
    with --strict). Run AFTER a compile, since it reads the produced log.

    \b
    Example:
        $ scitex-writer check-overflow
        $ scitex-writer check-overflow -t supplementary --strict
        $ scitex-writer check-overflow --max-pt 2
    """
    from ... import checks

    result = checks.overflow(project, doc_type=doc_type, strict=strict, max_pt=max_pt)
    if as_json:
        _emit_json(result)
        return 0 if result.get("success") else 1
    out = (result.get("stdout") or "").rstrip()
    if out:
        click.echo(out)
    err = (result.get("stderr") or "").rstrip()
    if err:
        click.echo(err, err=True)
    return result.get("exit_code", 0)


@main_group.command("check-number-literals")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option(
    "-t",
    "--doc-type",
    type=click.Choice(["manuscript", "supplementary", "revision", "all"]),
    default="all",
)
@click.option(
    "--level",
    type=click.Choice(["off", "warn", "error"]),
    default=None,
    help="Severity: off (default), warn or error. Overrides env/config.",
)
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def check_number_literals_cmd(project, doc_type, level, as_json):
    """Report numbers typed by hand into the text instead of cited as claims.

    A result belongs in \\vclaim{<id>}, which ties it to the file that produced
    it. Any other number goes into \\noclaim{...} or, by kind, into
    number_literals.allow in config.yaml.

    \b
    Example:
        $ scitex-writer check-number-literals --level warn
        $ scitex-writer check-number-literals -t supplementary --level error
    """
    from ... import checks

    result = checks.number_literals(project, doc_type=doc_type, level=level)
    if as_json:
        _emit_json(result)
        return 0 if result.get("success") else 1
    out = (result.get("stdout") or "").rstrip()
    if out:
        click.echo(out)
    err = (result.get("stderr") or "").rstrip()
    if err:
        click.echo(err, err=True)
    return result.get("exit_code", 0)


@main_group.command("check-printed-numbers")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option(
    "--strict",
    is_flag=True,
    default=False,
    help="Another value in the PDF is an error (non-zero exit).",
)
@click.option(
    "--counts",
    is_flag=True,
    default=False,
    help="Only how many: no file name, number or text of the paper.",
)
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def check_printed_numbers_cmd(project, strict, counts, as_json):
    """List the numbers that the PDF shows differently from your text.

    The template of 1.0.0 to 2.61 rounded \\num, \\SI, \\qty and S columns to
    three figures: 12345 was printed as 12 300, and 5 as 5.00. Use this on a
    paper that is already sent. It also names numbers such as 1,234, which
    siunitx reads as 1.234. Nothing is changed; no LaTeX is needed.

    Writers 2.0.0 to 2.63.0 cut the numbers of a table from a CSV to three
    decimal places (0.04996 became 0.05). These cells are named too. They do
    not count for --strict: this version prints them as they are written.

    The template's line counts only in packages.tex. The same line in another
    file is your own setting: the place is named, its numbers are not listed.

    \b
    Example:
        $ scitex-writer check-printed-numbers
        $ scitex-writer check-printed-numbers -p ~/proj/my-paper --json
        $ scitex-writer check-printed-numbers --counts --json
    """
    from ... import checks, rounding

    if counts:
        # Straight to the counting function: nothing else may speak here.
        found = rounding.count_numbers(project)
        if as_json:
            _emit_json(found)
        else:
            click.echo("\n".join(f"{name}: {n}" for name, n in found.items()))
        wrong = found["values_changed"] + found["commas_misread"]
        return int(bool(found["failed"] or (strict and wrong)))

    result = checks.printed_numbers(project, strict=strict)
    if as_json:
        _emit_json(result)
    else:
        click.echo(result["stdout"])
    return result["exit_code"]


@main_group.command("check-languages")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option("-l", "--language", default=None, help="Only this one, e.g. ja.")
@click.option(
    "--confirm",
    metavar="TEXT",
    default=None,
    help="Record that this text (or 'all') says the same in both languages.",
)
@click.option("--by", default=None, help="Who confirms (with --confirm).")
@click.option(
    "--kind",
    type=click.Choice(["person", "agent"]),
    default=None,
    help="Whether a person or an agent confirms (with --confirm).",
)
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def check_languages_cmd(project, language, confirm, by, kind, as_json):
    """Compare a paper with its translations under languages/<lang>/.

    The translation holds the same paths as the paper, only for texts that
    differ, and config.yaml names it: languages: {original: en, others: [ja]}.
    Named are values, citations, references and floats that only one side has,
    and paragraphs that changed on one side since both were confirmed. Whether
    a translation is right needs a reader.

    \b
    Example:
        $ scitex-writer check-languages
        $ scitex-writer check-languages -p ~/proj/my-paper -l ja --json
        $ scitex-writer check-languages --by "A. Doe" --kind person \\
            --confirm 01_manuscript/contents/results.tex
    """
    from ... import checks

    result = checks.languages(
        project, language=language, confirm=confirm, by=by, kind=kind
    )
    if as_json:
        _emit_json(result)
    else:
        click.echo((result.get("stdout") or result.get("error") or "").rstrip())
        if result.get("stderr"):
            click.echo(result["stderr"].rstrip(), err=True)
    return result.get("exit_code", 1)


@main_group.command("check-paper-symlink")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option(
    "--level",
    type=click.Choice(["off", "warn", "error", "repair"]),
    default=None,
    help="Severity: off, warn (default), error, or repair. Overrides env/config.",
)
@click.option(
    "--force-after-backup",
    is_flag=True,
    default=False,
    help="On repair, convert even a diverged paper/ dir -- but back it up first.",
)
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def check_paper_symlink_cmd(project, level, force_after_backup, as_json):
    """Detect/repair drift in the `paper` -> `.scitex/writer` convenience symlink.

    `paper -> .scitex/writer` is a private convention -- disabled (off) by
    default. When `paper` silently becomes a REAL directory it diverges into
    two manuscript copies; this finds that drift. With --level repair it fixes
    the safe cases, but NEVER deletes diverged content (use --force-after-backup
    to back it up first). Severity precedence: --level > env
    SCITEX_WRITER_PAPER_SYMLINK > ./config.yaml > ~/.scitex/writer/config.yaml.

    \b
    Example:
        $ scitex-writer check-paper-symlink
        $ scitex-writer check-paper-symlink --level repair
        $ scitex-writer check-paper-symlink --level repair --force-after-backup
    """
    from ... import checks

    result = checks.paper_symlink(
        project, level=level, force_after_backup=force_after_backup
    )
    if as_json:
        _emit_json(result)
        return 0 if result.get("success") else 1
    out = (result.get("stdout") or "").rstrip()
    if out:
        click.echo(out)
    err = (result.get("stderr") or "").rstrip()
    if err:
        click.echo(err, err=True)
    return result.get("exit_code", 0)


@main_group.command("check-references")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option(
    "-t",
    "--doc-type",
    type=click.Choice(["manuscript", "supplementary", "all"]),
    default="all",
)
@click.option(
    "--log",
    "parse_log",
    is_flag=True,
    default=False,
    help="Also parse LaTeX .log files for cross-ref/citation warnings.",
)
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def check_references_cmd(project, doc_type, parse_log, as_json):
    """Validate cross-references, citations, labels, and duplicate headings.

    Duplicate \\section headings (e.g. "Figures" rendered twice) are flagged
    from the compiled manuscript .tex.

    \b
    Example:
        $ scitex-writer check-references
        $ scitex-writer check-references --log
    """
    from ... import checks

    result = checks.references(project, doc_type=doc_type, parse_log=parse_log)
    if as_json:
        _emit_json(result)
        return 0 if result.get("success") else 1
    out = (result.get("stdout") or "").rstrip()
    if out:
        click.echo(out)
    err = (result.get("stderr") or "").rstrip()
    if err:
        click.echo(err, err=True)
    return result.get("exit_code", 0)


@main_group.command("check-citation-trust")
@click.option("-p", "--project", default=".", help="Project path.")
@click.option(
    "--level",
    type=click.Choice(["off", "warn", "error"]),
    default=None,
    help="Severity: off, warn (default), or error. Overrides env/config.",
)
@click.option(
    "--offline",
    is_flag=True,
    default=False,
    help="Never touch the network (deterministic; unresolved != trustworthy).",
)
@click.option(
    "--min-confidence",
    type=float,
    default=None,
    help="Minimum title-match confidence for a VERIFIED verdict (default 0.8).",
)
@click.option(
    "--no-cache",
    is_flag=True,
    default=False,
    help="Ignore (and do not write) the cached verdicts; re-verify everything.",
)
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def check_citation_trust_cmd(
    project, level, offline, min_confidence, no_cache, as_json
):
    """Verify every \\cite resolves to a REAL, trustworthy source (scitex-scholar).

    Beyond "the key exists in the .bib": each cited entry is resolved against
    CrossRef/OpenAlex/arXiv/SemanticScholar via scitex-scholar and classified.
    verified -> pass; unverified/stub/unlinked -> warning; hallucinated -> error.
    FAILS LOUDLY (never silently passes) when it cannot run -- scholar missing,
    no network, bib unresolvable. Verdicts are cached under
    .scitex/writer/runtime/. Note: retracted/predatory venues are NOT checked.

    \b
    Example:
        $ scitex-writer check-citation-trust
        $ scitex-writer check-citation-trust --offline
        $ scitex-writer check-citation-trust --level error --no-cache
    """
    from ... import checks

    result = checks.citation_trust(
        project,
        level=level,
        offline=offline,
        min_confidence=min_confidence,
        no_cache=no_cache,
    )
    if as_json:
        _emit_json(result)
        return 0 if result.get("success") else 1
    out = (result.get("stdout") or "").rstrip()
    if out:
        click.echo(out)
    err = (result.get("stderr") or "").rstrip()
    if err:
        click.echo(err, err=True)
    return result.get("exit_code", 0)


@main_group.command("check-pdf-layout")
@click.argument("pdf_file", type=click.Path(dir_okay=False, readable=False))
@click.option(
    "--strict",
    is_flag=True,
    default=False,
    help="Accepted as in the other checks: ERROR fails with and without it, LOOK never.",
)
@click.option("--json", "as_json", is_flag=True, default=False, help="Emit JSON.")
def check_pdf_layout_cmd(pdf_file, strict, as_json):
    """Find layout faults a reader sees at once in PDF_FILE, however it was made.

    ERROR (exit code 1) is proven by the positions on the page: text that runs
    off the page, letters on top of each other, a squeezed table column. LOOK
    never fails, not even with --strict: open the page and judge, for example
    whether a heading stands alone at its foot or a last page is short on purpose.

    \b
    Example:
        $ scitex-writer check-pdf-layout 01_manuscript/manuscript.pdf
        $ scitex-writer check-pdf-layout proposal.pdf --strict
    """
    from ... import checks

    result = checks.pdf_layout(pdf_file, strict=strict)
    if as_json:
        _emit_json(result)
        return result["exit_code"]
    if result["stdout"]:
        click.echo(result["stdout"])
    if result["stderr"]:
        click.echo(result["stderr"], err=True)
    return result["exit_code"]


# EOF
