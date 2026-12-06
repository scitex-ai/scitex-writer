#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/check_citations.py
# Purpose: Pre-compile CITATION GATE -- before a research manuscript is
#          compiled, check every \cite key actually used in the document against
#          its bibliography entry and FAIL the build if a cited entry is a
#          scholar STUB (auto-generated placeholder that has not yet been
#          resolved to a real, verified source). A stub reference must never
#          reach a compiled manuscript ("一発アウト"): it is either a
#          hallucinated citation or an unfinished lookup.
#
#          This is the COMPILER-OWNS half of the citation->clew verification
#          contract (neurovista, operator-directed 2026-07-01). It is fully
#          LOCAL -- no clew/scholar dependency -- so it delivers the root-fix
#          immediately and would have failed the neurovista build on the
#          PintoOrellana2023 stub at source. The CLEW-OWNS half (querying clew
#          for per-key scholar verification status) slots in later behind the
#          same report once clew defines its batch lookup; until then this gate
#          catches the stub stamps scholar already writes.
#
#          The gate reads the bib that bibtex actually reads: it parses the
#          \bibliography{}/\addbibresource{} target from the tex and resolves it
#          relative to the tex, FOLLOWING SYMLINKS (real trees point
#          contents/bibliography.bib at a possibly-legacy enriched bib, not
#          necessarily 00_shared). --bib overrides; conventional fallbacks apply
#          only when no \bibliography target is found.
#
#          A STUB is detected by the markers scholar stamps into the entry:
#            * note    contains "Auto-generated stub"   (STUB_NOTE_MARKERS)
#            * journal contains "Pending scitex-scholar metadata lookup"
#                                                        (STUB_JOURNAL_MARKERS)
#          A cited entry matching ANY marker is a stub and gates. "No DOI" is
#          deliberately NOT a sole stub trigger -- many legitimate references
#          (books, arXiv preprints, conference papers) have no DOI, so failing
#          on that alone would be a false positive. Missing-DOI cited entries
#          are surfaced as an informational note only. The marker lists are
#          module constants so scholar's authoritative stamp fields can be
#          extended without touching the logic.
#
#          DEFAULT depends on project type: a *research* project (marked by
#          .scitex/dev/config.yaml `project-type: research`) defaults to
#          `error` (gate ON -> FAIL); any other project defaults to `warn`
#          (loud, non-blocking). CLI/env/config always override the default.
#
# Usage:
#   python check_citations.py [project_dir]
#                             [--tex PATH ...] [--bib PATH]
#                             [--level off|warn|error]
#
# Self-contained: stdlib + optional PyYAML (only to read config files).

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _citation_banner import reset_banner, write_banner_tex  # noqa: E402
from _citation_sources import (  # noqa: E402,F401  (re-exported API)
    _BIB_CMD_RE,
    _CITE_RE,
    _COMPILED_OUTPUTS,
    _FALLBACK_BIBS,
    _NON_SOURCE_DIRS,
    _is_buildable_source,
    _is_compiled_output,
    _is_current,
    _load_text,
    _parse_fields,
    _resolve_one_bib,
    _resolve_tex_paths,
    _strip_tex_comments,
    extract_cited_keys,
    iter_bib_entries,
    resolve_bib_paths,
)
from _severity import resolve_level  # noqa: E402

GREEN = "\033[0;32m"
YELLOW = "\033[1;33m"
RED = "\033[0;31m"
DIM = "\033[0;90m"
BOLD = "\033[1m"
NC = "\033[0m"

PASS_COUNT = 0
WARN_COUNT = 0
FAIL_COUNT = 0

_LEVELS = ("off", "warn", "error", "banner")

# Where the banner-mode compile artifact is written. The flattener
# (compile_tex_structure.py) injects this file after \begin{document} when it
# exists. Path is derivable identically from the project root on both sides.
_BANNER_TEX = ".scitex/writer/.citation_banner.tex"

# Scholar stub stamps (lowercase substring match). Authoritative source is
# scitex-scholar; extend here when scholar adds/renames a stamp field.
STUB_NOTE_MARKERS = ("auto-generated stub",)
STUB_JOURNAL_MARKERS = ("pending scitex-scholar metadata lookup",)


def log_pass(msg):
    global PASS_COUNT
    print(f"  {GREEN}[PASS]{NC} {msg}")
    PASS_COUNT += 1


def log_warn(msg):
    global WARN_COUNT
    print(f"  {YELLOW}[WARN]{NC} {msg}")
    WARN_COUNT += 1


def log_fail(msg):
    global FAIL_COUNT
    print(f"  {RED}[FAIL]{NC} {msg}")
    FAIL_COUNT += 1


def log_detail(msg):
    print(f"    {DIM}{msg}{NC}")


def stub_reason(fields):
    """Return a human reason string if the entry is a scholar stub, else None."""
    note = fields.get("note", "").lower()
    for marker in STUB_NOTE_MARKERS:
        if marker in note:
            return f'note="{fields.get("note", "")}"'
    journal = fields.get("journal", "").lower()
    for marker in STUB_JOURNAL_MARKERS:
        if marker in journal:
            return f'journal="{fields.get("journal", "")}"'
    return None


def _is_research_project(project_dir):
    """True iff .scitex/dev/config.yaml marks this a ``project-type: research``.

    Mirrors check_clew_verify._is_research_project so both gates share one
    research-mode signal. PyYAML optional; falls back to a textual marker scan.
    """
    cfg = Path(project_dir) / ".scitex" / "dev" / "config.yaml"
    if not cfg.is_file():
        return False
    try:
        text = cfg.read_text(encoding="utf-8")
    except OSError:
        return False
    try:
        import yaml

        data = yaml.safe_load(text) or {}
        if isinstance(data, dict):
            return str(data.get("project-type", "")).strip().lower() == "research"
    except Exception:
        pass
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("project-type:"):
            return stripped.split(":", 1)[1].strip().strip("\"'").lower() == "research"
    return False


def audit_citations(cited_keys, entries):
    """Classify each cited key against the bibliography.

    Returns (stubs, missing, no_doi):
      stubs   -> list of (key, reason) whose entry is a scholar stub
      missing -> sorted list of cited keys with no bibliography entry
      no_doi  -> sorted list of cited keys whose entry has no DOI (info only)
    """
    stubs = []
    missing = []
    no_doi = []
    for key in sorted(cited_keys):
        fields = entries.get(key)
        if fields is None:
            missing.append(key)
            continue
        reason = stub_reason(fields)
        if reason is not None:
            stubs.append((key, reason))
        elif not fields.get("doi", "").strip():
            no_doi.append(key)
    return stubs, missing, no_doi


def main():
    parser = argparse.ArgumentParser(
        description="Pre-compile citation gate: FAIL when a cited reference is a "
        "scholar stub (unresolved/placeholder). Defaults ON (error) for research "
        "projects, warn otherwise. `banner` level compiles anyway but stamps a "
        "red page-1 banner."
    )
    parser.add_argument("project_dir", nargs="?", default=".")
    parser.add_argument(
        "--tex",
        action="append",
        default=None,
        help="Tex file(s)/glob(s) to scan for \\cite keys (repeatable). "
        "Defaults to $SCITEX_WRITER_COMPILED_TEX while no source is newer than "
        "it, else every buildable source *.tex under the project (legacy/, "
        "archive/, logs/, *_diff.tex and the compiled documents skipped).",
    )
    parser.add_argument(
        "--bib",
        default=None,
        help="Bibliography .bib to read entries from. Default: resolve the "
        "\\bibliography{}/\\addbibresource{} target from the tex (symlink-"
        "followed), else conventional fallbacks.",
    )
    parser.add_argument(
        "--level",
        choices=list(_LEVELS),
        default=None,
        help="Severity: off, warn, error, or banner. Overrides env and config.",
    )
    args = parser.parse_args()

    project_dir = Path(args.project_dir).resolve()
    research = _is_research_project(project_dir)
    default = "error" if research else "warn"
    level = resolve_level(
        "citations",
        args.level,
        project_dir,
        default=default,
        env_var="SCITEX_WRITER_CITATIONS",
    )
    kind = "research" if research else "non-research"
    print(f"\n{BOLD}=== Citation Gate (level={level}, {kind}) ==={NC}\n")

    # Always clear a stale banner artifact from a previous compile first, so a
    # now-clean (or non-banner) run can never re-inject an old banner.
    reset_banner(project_dir)

    if level == "off":
        print(
            f"  {DIM}[INFO]{NC} citation gate is disabled (level=off). "
            f"Set citations.level or --level to enable."
        )
        _summary()
        return 0

    report = log_fail if level == "error" else log_warn

    tex_paths = _resolve_tex_paths(project_dir, args.tex)
    cited_keys = extract_cited_keys(_load_text(tex_paths))
    if not cited_keys:
        log_warn("no \\cite keys found in the scanned tex -- nothing to check.")
        log_detail(f"scanned: {len(tex_paths)} tex file(s)")
        _summary()
        return 1 if FAIL_COUNT > 0 else 0

    bib_paths = resolve_bib_paths(project_dir, tex_paths, args.bib)
    if not bib_paths:
        log_warn(
            "no bibliography resolved (no \\bibliography target found and no "
            "fallback bib exists) -- nothing to check."
        )
        _summary()
        return 1 if FAIL_COUNT > 0 else 0
    for bp in bib_paths:
        log_detail(f"reading bib: {bp}")

    # Merge entries across all resolved bibs; first occurrence of a key wins
    # (matches bibtex, which uses the first entry it sees for a key).
    entries = {}
    for bp in bib_paths:
        for key, fields in iter_bib_entries(
            bp.read_text(encoding="utf-8", errors="replace")
        ):
            entries.setdefault(key, fields)
    stubs, missing, no_doi = audit_citations(cited_keys, entries)

    if stubs:
        report(
            f"{len(stubs)} cited reference(s) are unresolved scholar stubs -- "
            f"replace with a real, verified source before compiling:"
        )
        for key, reason in stubs:
            log_detail(f"\\cite{{{key}}} -> STUB ({reason})")
        if level == "banner":
            # Accepted-risk draft mode: the compile PROCEEDS but a red page-1
            # banner (written here, injected by the flattener) makes the
            # unresolved citations impossible to miss. clew_unreachable stays
            # False until the clew-verified half is wired in.
            path = write_banner_tex(project_dir, stubs, clew_unreachable=False)
            log_detail(f"banner mode: wrote red page-1 banner -> {path}")
        else:
            log_detail(
                "fix: resolve each key via scitex-scholar (DOI + real metadata), "
                "or remove the citation. Override with citations.level if intended."
            )
    else:
        log_pass(f"all {len(cited_keys)} cited reference(s) are non-stub entries")

    # Missing entries and missing-DOI are informational (bibtex already flags
    # undefined citations; DOI-less entries are often legitimate). Never a FAIL.
    if missing:
        log_warn(f"{len(missing)} cited key(s) have no bibliography entry:")
        for key in missing:
            log_detail(f"\\cite{{{key}}} -> no entry in the resolved bib(s)")
    if no_doi:
        log_detail(
            f"note: {len(no_doi)} cited entry(ies) have no DOI (not a failure): "
            + ", ".join(no_doi[:10])
            + (" ..." if len(no_doi) > 10 else "")
        )

    _summary()
    return 1 if FAIL_COUNT > 0 else 0


def _summary():
    print()
    print(
        f"{BOLD}Summary:{NC} {GREEN}{PASS_COUNT} passed{NC}, "
        f"{YELLOW}{WARN_COUNT} warnings{NC}, {RED}{FAIL_COUNT} errors{NC}"
    )


if __name__ == "__main__":
    sys.exit(main())
