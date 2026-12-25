#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/check_overflow.py
# Purpose: Detect content that runs off the page -- wide tables/figures and
#          over-tall pages -- by parsing the LaTeX .log for `Overfull \hbox`
#          (too wide) and `Overfull \vbox` (too high) boxes produced by the
#          last compile. A tabular reports `in alignment at lines X--Y`, so a
#          table that is not shown entirely shows up here as a large hbox.
#          A figure or table taller than its page is no overfull box: LaTeX
#          reports `Float too large for page`, and its last lines run into the footer or
#          off the page.
#
#          A table from a CSV is shrunk to the text width. It says its size in the
#          log, and one whose letters end below `overflow.min_font_pt` (default
#          6pt) is named.
#
#          Boxes at or below `overflow.max_pt` (default 5pt) are treated as
#          cosmetic and ignored. Anything larger ->
#            WARNING with a hint (compilation already finished).
#          Without a PDF of the last compile there is nothing to judge: that is a
#          warning too, never a PASS.
#          With --strict (or overflow.strict: true, or
#          SCITEX_WRITER_LINT_STRICT=1) -> ERROR + non-zero exit.
#
# Usage:
#   python check_overflow.py [project_dir] [--doc-type manuscript]
#                            [--strict] [--max-pt 5]
#
# This runs AFTER compilation (it reads the produced .log), unlike
# check_limits.py which runs before. Self-contained: stdlib + optional PyYAML.

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _severity import resolve_level  # noqa: E402

# ANSI colors (match check_limits.py / check_references.py)
GREEN = "\033[0;32m"
YELLOW = "\033[1;33m"
RED = "\033[0;31m"
DIM = "\033[0;90m"
BOLD = "\033[1m"
NC = "\033[0m"

PASS_COUNT = 0
WARN_COUNT = 0
FAIL_COUNT = 0

_DOC_DIRS = {
    "manuscript": "01_manuscript",
    "supplementary": "02_supplementary",
    "revision": "03_revision",
}

_DEFAULT_MAX_PT = 5.0

# "Overfull \hbox (72.26999pt too wide) in alignment at lines 120--145"
# "Overfull \vbox (31.0pt too high) has occurred while \output is active"
_OVERFULL_RE = re.compile(
    r"Overfull \\(?P<kind>[hv])box \((?P<pts>\d+(?:\.\d+)?)pt too (?P<dim>wide|high)\)"
    r"(?:.*?in (?P<ctx>alignment|paragraph) at lines (?P<l1>\d+)--(?P<l2>\d+))?"
)

# "LaTeX Warning: Float too large for page by 25.78133pt on input line 6932."
_FLOAT_RE = re.compile(
    r"Float too large for page by (?P<pts>\d+(?:\.\d+)?)pt on input line (?P<line>\d+)"
)

# "scitex-table 9pt 612.3pt in 386.1pt 01_results", from the table itself
_TABLE_RE = re.compile(
    r"^scitex-table (?P<font>[\d.]+)pt (?P<width>[\d.]+)pt in (?P<line>[\d.]+)pt (?P<name>.*)$",
    re.M,
)
_DEFAULT_MIN_FONT_PT = 6.0

# context -> (human label, fix hint)
_HINTS = {
    "alignment": (
        "table too wide",
        "wrap the tabular in \\resizebox{\\linewidth}{!}{...}, use a landscape "
        "page, drop/merge columns, or \\footnotesize",
    ),
    "paragraph": (
        "text too wide",
        "often a long URL or unbreakable token -- use \\url{}/\\seqsplit, allow "
        "hyphenation, or rephrase",
    ),
    "float": (
        "figure or table taller than its page (look at its last lines)",
        "shorten the caption, make the figure smaller, split the table, or set "
        "it in \\footnotesize",
    ),
    "page": (
        "content too tall for the page",
        "move a float, shorten the text, or allow \\raggedbottom",
    ),
}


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


def load_overflow_config(config_path):
    """Load the ``overflow:`` block from a doc-type config YAML.

    Returns the dict, ``{}`` when there is no block, or ``None`` on a hard
    error (missing PyYAML, invalid YAML, wrong shape) -- a fail-loud signal
    the caller turns into a non-zero exit.
    """
    try:
        import yaml
    except ImportError:
        print(
            f"{RED}ERROR:{NC} PyYAML not installed -- cannot read overflow "
            f"config from {config_path}. Fix: pip install pyyaml",
            file=sys.stderr,
        )
        return None
    if not config_path.exists():
        return {}
    try:
        data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        print(f"{RED}ERROR:{NC} {config_path} is not valid YAML: {e}", file=sys.stderr)
        return None
    overflow = data.get("overflow")
    if overflow is None:
        return {}
    if not isinstance(overflow, dict):
        print(
            f"{RED}ERROR:{NC} `overflow:` in {config_path} must be a mapping, "
            f"got {type(overflow).__name__}",
            file=sys.stderr,
        )
        return None
    return overflow


def resolve_log(doc_dir, doc_type):
    """The LaTeX .log of the document, or ``None``. No other .log will do: the
    one of the compile script holds no boxes, so it always looked fine."""
    candidates = [
        doc_dir / "logs" / f"{doc_type}.log",
        doc_dir / f"{doc_type}.log",
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


_NO_PDF_RE = re.compile(r"no output PDF file produced|Emergency stop\.|No pages of output")
_EVENTS_TAIL = 400_000


def _last_compile(project_dir, doc_type):
    """(start, succeeded) of the last compile in the event log, or ``None``."""
    try:
        with open(project_dir / "logs" / "compile-events.jsonl", "rb") as events:
            events.seek(0, 2)
            events.seek(max(0, events.tell() - _EVENTS_TAIL))
            lines = events.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return None
    start, name, succeeded = None, None, False
    for line in lines:
        try:
            event = json.loads(line)
            if event["doc_type"] != doc_type:
                continue
            if event["kind"] == "attempt":
                start = datetime.fromisoformat(event["ts"]).timestamp()
                name, succeeded = event["attempt_id"], False
            elif event["kind"] == "success" and event["attempt_id"] == name:
                succeeded = True
        except (ValueError, KeyError, TypeError):
            continue  # a cut line, or a record of another kind
    return None if start is None else (start, succeeded)


def why_not_checked(project_dir, doc_dir, doc_type, log_text):
    """Why the .log does not tell how the pages look now; ``None`` when it does."""
    pdf = doc_dir / f"{doc_type}.pdf"
    if not pdf.is_file():
        return f"there is no {doc_dir.name}/{pdf.name}"
    if _NO_PDF_RE.search(log_text):
        return "the last compile stopped before it made a PDF"
    last = _last_compile(project_dir, doc_type)
    # A second for file systems that keep no fractions.
    if last and not last[1] and pdf.stat().st_mtime < last[0] - 1:
        return f"the last compile made no PDF; {pdf.name} is of an earlier one"
    return None


def parse_overflows(log_text, min_pt):
    """Yield overflow boxes at or above ``min_pt`` as dicts.

    Keys: kind ('h'/'v'), pts (float), dim ('wide'/'high'),
    context ('alignment'/'paragraph'/'float'/'page'), lines (str or None).
    """
    seen = set()
    out = []
    for m in _OVERFULL_RE.finditer(log_text):
        pts = float(m.group("pts"))
        if pts < min_pt:
            continue
        ctx = m.group("ctx") or "page"
        l1, l2 = m.group("l1"), m.group("l2")
        lines = f"{l1}--{l2}" if l1 else None
        # de-duplicate identical box reports (multi-pass compiles repeat them)
        key = (m.group("kind"), round(pts, 2), ctx, lines)
        if key in seen:
            continue
        seen.add(key)
        out.append(
            {
                "kind": m.group("kind"),
                "pts": pts,
                "dim": m.group("dim"),
                "context": ctx,
                "lines": lines,
            }
        )
    for m in _FLOAT_RE.finditer(log_text):
        pts, line = float(m.group("pts")), m.group("line")
        key = ("v", round(pts, 2), "float", line)
        if pts < min_pt or key in seen:
            continue
        seen.add(key)
        out.append(
            {"kind": "v", "pts": pts, "dim": "high", "context": "float", "lines": line}
        )
    return out


def small_tables(log_text, min_font_pt):
    """(name, letter size in pt) of each table printed below ``min_font_pt``."""
    # LaTeX breaks the lines of its log after 79 characters.
    log_text = re.sub(r"(?m)^(scitex-table .{66})\n", r"\1", log_text)
    sizes = {}  # the last pass counts
    for found in _TABLE_RE.finditer(log_text):
        font, width, line = (float(found.group(k)) for k in ("font", "width", "line"))
        sizes[found.group("name").strip()] = font * min(1, line / width if width else 1)
    return [(name, size) for name, size in sizes.items() if size < min_font_pt]


def report_small_table(name, size, min_font_pt, strict):
    msg = f"table {name}: its letters are {size:.1f}pt on the page (below {min_font_pt:g}pt)"
    (log_fail if strict else log_warn)(msg)
    log_detail("fix: round the numbers in the CSV, or split the table")


def report(box, strict):
    label, hint = _HINTS[box["context"]]
    word = "lines" if "--" in (box["lines"] or "") else "line"
    where = f" at {word} {box['lines']}" if box["lines"] else ""
    msg = f"{label}{where}: {box['pts']:.1f}pt too {box['dim']}"
    (log_fail if strict else log_warn)(msg)
    log_detail(f"fix: {hint}")


def main():
    parser = argparse.ArgumentParser(
        description="Detect off-page content (wide tables/figures, over-tall "
        "pages) from the LaTeX .log produced by the last compile."
    )
    parser.add_argument("project_dir", nargs="?", default=".")
    parser.add_argument("--doc-type", choices=list(_DOC_DIRS), default="manuscript")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Promote overflow warnings to errors (non-zero exit).",
    )
    parser.add_argument(
        "--level",
        choices=["off", "warn", "error"],
        default=None,
        help="Severity: warn (default), off, or error. Overrides env and "
        "config; --strict is a tightening alias for error.",
    )
    parser.add_argument(
        "--max-pt",
        type=float,
        default=None,
        help=f"Ignore boxes overflowing by <= this many pt (default "
        f"{_DEFAULT_MAX_PT}; overridden by overflow.max_pt in config).",
    )
    parser.add_argument(
        "--just-compiled",
        action="store_true",
        help="The compile itself asks, right after LaTeX made the PDF.",
    )
    args = parser.parse_args()

    project_dir = Path(args.project_dir).resolve()
    doc_dir = project_dir / _DOC_DIRS[args.doc_type]
    config_path = project_dir / "config" / f"config_{args.doc_type}.yaml"

    print(f"\n{BOLD}=== Overflow Check ({args.doc_type}) ==={NC}\n")

    cfg = load_overflow_config(config_path)
    if cfg is None:
        return 1  # hard error already printed loudly

    level = resolve_level(
        "overflow",
        args.level,
        project_dir,
        default="warn",
        env_var="SCITEX_WRITER_OVERFLOW",
        legacy_strict=args.strict or bool(cfg.get("strict", False)),
    )
    if level == "off":
        print(
            f"  {DIM}[INFO]{NC} overflow check is disabled (level=off). "
            f"Set overflow.level or --level to enable."
        )
        print(
            f"\n{BOLD}Summary:{NC} {GREEN}0 passed{NC}, "
            f"{YELLOW}0 warnings{NC}, {RED}0 errors{NC}"
        )
        return 0
    strict = level == "error"
    if args.max_pt is not None:
        min_pt = args.max_pt
    elif cfg.get("max_pt") is not None:
        min_pt = float(cfg["max_pt"])
    else:
        min_pt = _DEFAULT_MAX_PT

    if not doc_dir.exists():
        print(f"{RED}ERROR:{NC} {doc_dir} not found", file=sys.stderr)
        return 1

    log_file = resolve_log(doc_dir, args.doc_type)
    if log_file is None:
        log_text, why = "", f"No .log found under {doc_dir.name}/"
    else:
        log_text, why = log_file.read_text(encoding="utf-8", errors="replace"), None
        if not args.just_compiled:
            why = why_not_checked(project_dir, doc_dir, args.doc_type, log_text)
    boxes = parse_overflows(log_text, min_pt)

    min_font_pt = float(cfg.get("min_font_pt") or _DEFAULT_MIN_FONT_PT)
    small = small_tables(log_text, min_font_pt)
    for name, size in small:
        report_small_table(name, size, min_font_pt, strict)

    if why:
        (log_fail if strict else log_warn)(f"not checked: {why}")
        log_detail("fix: compile, then check again")
    elif not boxes:
        log_pass(f"no overflow > {min_pt:g}pt in {log_file.name}")
    if boxes:
        # tables first (most likely the user-visible "not shown entirely")
        boxes.sort(key=lambda b: (b["context"] != "alignment", -b["pts"]))
        for box in boxes:
            report(box, strict)

    print()
    print(
        f"{BOLD}Summary:{NC} {GREEN}{PASS_COUNT} passed{NC}, "
        f"{YELLOW}{WARN_COUNT} warnings{NC}, {RED}{FAIL_COUNT} errors{NC}"
    )
    if FAIL_COUNT + WARN_COUNT == (1 if why else 0):
        return int(FAIL_COUNT > 0)
    if FAIL_COUNT > 0:
        print(
            f"\n{RED}Content overflows the page or is too small (strict) -- fix before submission.{NC}"
        )
        return 1
    if WARN_COUNT > 0:
        print(
            f"\n{YELLOW}Content overflows the page or is too small. Set overflow.strict: true "
            f"(or --strict) to make this an error.{NC}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
