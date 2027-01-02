#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# Timestamp: "2025-11-12 14:19:14 (ywatanabe)"

r"""
Fast recursive TeX structure compiler.

Replaces \input{} commands with file contents in single pass.
Performance: O(n) instead of O(n²).
"""

import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _build_id import (  # noqa: E402
    generate_build_id,
    inject_build_metadata,
    register_build,
)
from _cjk_text import CjkNotPossible, prepare_cjk  # noqa: E402
from _engine_macros import inject_engine_macros  # noqa: E402
from _expand_inputs import (  # noqa: E402,F401  (re-exported)
    _is_style_input,
    _style_fallback,
    expand_inputs,
    runtime_text,
)
from _figure_anchors import inject_recorder as inject_figure_recorder  # noqa: E402
from _float_placement import place_referenced_floats  # noqa: E402
from _label_words import COUNT_LINE, count_line, label_words  # noqa: E402
from _printed_claims import count_printed_claims  # noqa: E402
from _project_pictures import link_project_pictures  # noqa: E402
from _rounded_numbers import notice  # noqa: E402
from _signature_footer import (  # noqa: E402
    build_footer_injection,
    footer_already_present,
    resolve_signature_footer_enabled,
    resolve_writer_version,
)
from _symbol_text import prepare_symbols  # noqa: E402
from _tectonic_compat import apply_tectonic_compat  # noqa: E402
from _tex_signature import generate_signature  # noqa: E402
from _theme import read_config_theme as _read_config_theme  # noqa: E402,F401
from _theme import resolve_dark_mode as _resolve_dark_mode  # noqa: E402
from _unwritten_rule import leave_out_unwritten  # noqa: E402
from _unwritten_rule import load as load_unwritten_rule  # noqa: E402
from _user_preamble import inject_user_preamble  # noqa: E402
from _verification_box import drop_box_without_marks  # noqa: E402

# Unique marker for the inlined dark-mode block; also used as the idempotency
# sentinel so a repeated flatten does not stack a second copy.
DARK_MODE_SENTINEL = "% Dark mode styling (inlined at compile time)"

# The citation gate (banner mode) writes this artifact under the project root;
# when present it is injected right AFTER \begin{document} (before \maketitle)
# so a red "unverified citations" box lands at the top of page 1. Its first
# line is also the idempotency sentinel (a reflatten must not stack a copy).
CITATION_BANNER_ARTIFACT = ".scitex/writer/.citation_banner.tex"
CITATION_BANNER_SENTINEL = "scitex-writer citation banner"

# Idempotency sentinel for the auto-injected clew "Provenance marks" intro
# section (\clewIntro), placed near document start (after \end{frontmatter},
# else after \begin{document}) when the clew `intro` toggle is active.
CLEW_INTRO_SENTINEL = "% SciTeX clew intro section (inlined at compile time)"

# Line-anchored detectors for the clew presentation toggles that the flattened
# content carries (the toggles file is \input via packages.tex, so a
# \clewpres<name>true line lands in expanded_content when the toggle is on).
_CLEW_SIGNATURE_TOGGLE_RE = re.compile(r"(?m)^\s*\\clewpressignaturetrue\b")
_CLEW_INTRO_TOGGLE_RE = re.compile(r"(?m)^\s*\\clewpresintrotrue\b")


def _generated_word_count_pattern():
    """Recognize the shipped front-matter layouts without consuming prose."""
    directory = r"(?:\./)?01_manuscript/contents/wordcounts/"

    def read(section):
        return rf"\\readwordcount\{{{directory}{section}_count\.txt\}}"

    def noun(section, singular, plural):
        return (
            rf"\\readwordcountnoun\{{{directory}{section}_count\.txt\}}"
            rf"\{{{singular}\}}\{{{plural}\}}"
        )

    figure = rf"(?:{read('figure')}\s+figures|{noun('figure', 'figure', 'figures')})"
    table = (
        rf"(?:{read('table')}\s+tables|\\scitextabletotal\{{\}}\s+tables"
        r"|\\scitextabletotalnoun\{table\}\{tables\})"
    )
    abstract = rf"(?:{read('abstract')}\s+words|{noun('abstract', 'word', 'words')})"
    imrd = rf"(?:{read('imrd')}\s+words|{noun('imrd', 'word', 'words')})"
    sections = (
        rf"{read(section)}\s+for\s+{section}"
        for section in ("introduction", "methods", "results", "discussion")
    )
    breakdown = r",\s*".join(sections)
    summary = (
        rf"{figure},\s*{table},\s*{abstract}\s+for\s+abstract,\s+and\s+"
        rf"{imrd}\s+for\s+main\s+text(?:\s*\({breakdown}\))?"
    )
    current = rf"\\scitexcountline\{{{directory}line\.txt\}}\{{\s*{summary}\s*\}}"
    # The lines count_line() puts into a translated copy are Writer's own, too.
    translated = "|".join(re.escape(line) for line in COUNT_LINE.values())
    return re.compile(
        rf"(?m)^[ \t]*(?:\\noindent\s*\\small\s*"
        rf"(?:{current}|{summary}|{translated})\s*\\normalsize"
        rf"|\\begin\{{wordcount\}}\s*{summary}\s*\\end\{{wordcount\}})[ \t]*$"
    )


_GENERATED_WORD_COUNT = _generated_word_count_pattern()
_WORD_TOTAL_FILE = (
    r"(?:abstract|introduction|methods|results|discussion|imrd)_count\.txt\b"
)
_EXPLICIT_COUNT_READ = re.compile(
    rf"\\readwordcount(?:noun)?\s*\{{[^{{}}\n]*{_WORD_TOTAL_FILE}"
    rf'|\\openin\s*(?:\\[A-Za-z@]+|\d+)\s*=?\s*(?:"[^"\n]*|[^\s{{}}"]*){_WORD_TOTAL_FILE}'
)
_CUSTOM_COUNT_READER = re.compile(
    r"\\readwordcount(?:noun)?\b\s*\{"
    r"(?![^{}\n]*(?:figure|table)_count\.txt\s*\})[^{}\n]+\}"
    r"|\\scitexcountline\s*\{[^{}\n]+\}"
)


def _omit_generated_word_count(content, base_tex):
    """Remove generated blocks from flattened TeX and reject remaining word totals."""
    mask_comments = load_unwritten_rule().mask_comments
    for match in reversed(list(_GENERATED_WORD_COUNT.finditer(mask_comments(content)))):
        begin, end = match.span()
        content = (
            content[:begin] + "% Generated word-count block omitted." + content[end:]
        )

    runtime = mask_comments(runtime_text(content, base_tex))
    masked = mask_comments(content)
    body = masked.partition(r"\begin{document}")[2]
    reference = _EXPLICIT_COUNT_READ.search(masked + "\n" + runtime)
    reference = reference or _CUSTOM_COUNT_READER.search(body + "\n" + runtime)
    if reference:
        raise ValueError(
            f"texcount is unavailable and Writer cannot safely omit a custom word-count "
            f"layout in {base_tex} (found {reference.group()!r}). "
            "Install texcount or remove the custom word-count reference."
        )
    return content


def compile_tex_structure(
    base_tex: Path,
    output_tex: Path,
    verbose: bool = True,
    dark_mode: bool = False,
    tectonic_mode: bool = False,
    signature_footer: bool = False,
    omit_word_count: bool = False,
    float_placement: str = "end",
) -> bool:
    r"""
    Compile TeX structure by expanding all \input{} commands.

    Args:
        base_tex: Base TeX file with \input commands
        output_tex: Output compiled TeX file
        verbose: Print progress
        dark_mode: Enable dark mode (black background, white text)
        tectonic_mode: Disable incompatible packages for tectonic engine
        signature_footer: Inject the opt-in visible footer (default OFF)
        omit_word_count: Omit generated word totals when texcount is unavailable
        float_placement: Place figures and tables at the end or near their first reference

    Returns:
        True if successful
    """
    if not base_tex.exists():
        print(f"ERROR: Base file not found: {base_tex}")
        return False

    if verbose:
        print(f"Compiling TeX structure: {base_tex}")
        print(f"Output: {output_tex}")
        if dark_mode:
            print("Dark mode: enabled")
        if tectonic_mode:
            print("Tectonic mode: enabled (disabling incompatible packages)")

    # Generate per-compilation build ID (#77)
    build_id = generate_build_id()
    if verbose:
        print(f"Build ID: build:{build_id}")

    # Expand all inputs recursively. A missing \input is FATAL (the PDF would
    # silently lack its text); collect every one and abort below.
    errors: list = []
    count_line(base_tex.parent.parent)
    expanded_content = expand_inputs(base_tex, errors=errors)
    if errors:
        print("ERROR: no PDF was made, because it would lack text:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        print("  Correct the name in \\input{...} or add the file.", file=sys.stderr)
        if any("latex_styles" in e for e in errors):
            print(
                "  Style files belong in 00_shared/latex_styles/, and "
                "contents/latex_styles must resolve to it.",
                file=sys.stderr,
            )
        return False

    # A new paper starts from sample text; what nobody wrote is not printed.
    runtime = runtime_text(expanded_content, base_tex)
    if base_tex.resolve().parent.name != "03_revision":
        expanded_content = leave_out_unwritten(expanded_content, runtime)
    if float_placement == "inline":
        expanded_content = place_referenced_floats(expanded_content, base_tex)
    expanded_content = drop_box_without_marks(expanded_content, runtime)
    expanded_content = count_printed_claims(expanded_content, runtime)

    expanded_content = inject_user_preamble(
        expanded_content, base_tex.resolve().parent.parent
    )
    if omit_word_count:
        try:
            expanded_content = _omit_generated_word_count(expanded_content, base_tex)
        except ValueError as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return False
    document = base_tex.resolve().parent
    for line in notice(document.parent, document.name):
        print(line, file=sys.stderr)
    # A picture named by its path in the project's main folder.
    expanded_content = link_project_pictures(expanded_content, base_tex)

    # Inject PDF metadata + \scitexBuildID macro (+ the LIVE \writer@version for
    # the clew colophon "Compiled by SciTeX Writer vX.Y.Z") before \begin{document}
    expanded_content = inject_build_metadata(
        expanded_content, build_id, writer_version=resolve_writer_version()
    )
    # Record where each included graphic lands, for <pdf>-anchors.json's
    # figure frames (_figure_anchors.py). Injected, not templated, so every
    # workspace gets it whatever its template version.
    expanded_content = inject_figure_recorder(expanded_content)
    # The writer's own macros (\noclaim, ...) for a project whose vendored
    # styles predate them; a no-op when the project's styles define them.
    expanded_content = inject_engine_macros(expanded_content)

    # Prepend signature (now includes Build ID line)
    signature = generate_signature(source_file=base_tex, build_id=build_id)
    expanded_content = signature + expanded_content

    # Check for SciTeX citation
    # Color codes (matching bash scripts)
    GREEN = "\033[0;32m"
    YELLOW = "\033[0;33m"
    NC = "\033[0m"  # No Color

    if (
        r"\cite{watanabe2025scitex" in expanded_content
        or r"\citep{watanabe2025scitex" in expanded_content
        or r"\citet{watanabe2025scitex" in expanded_content
    ):
        print(f"{GREEN}{'=' * 78}{NC}")
        print(f"{GREEN}Thank you for citing SciTeX Writer! 🙏{NC}")
        print("")
        print(f"{GREEN}Your support helps maintain this open-source project.{NC}")
        print(f"{GREEN}Citation found: \\cite{{{{watanabe2025scitex}}}}{NC}")
        print(f"{GREEN}{'=' * 78}{NC}")
        print("")
    else:
        print(f"{YELLOW}{'=' * 78}{NC}")
        print(f"{YELLOW}WARN: SciTeX Writer citation not found!{NC}")
        print("")
        print(f"{YELLOW}Please consider citing SciTeX Writer in your manuscript:{NC}")
        print("  \\cite{watanabe2025scitex}")
        print("")
        print(f"{YELLOW}Add this to your bibliography by including:{NC}")
        print("  00_shared/bib_files/scitex-system.bib")
        print("")
        print(f"{YELLOW}Or merge it with your existing bibliography files.{NC}")
        print(f"{YELLOW}{'=' * 78}{NC}")
        print("")

    # Apply tectonic compatibility if enabled
    if tectonic_mode:
        expanded_content = apply_tectonic_compat(expanded_content, base_tex)

    # Inject dark mode styling if enabled
    if dark_mode:
        # Read dark_mode.tex content and inline it (avoid \input path issues)
        dark_mode_file = (
            base_tex.parent.parent / "00_shared" / "latex_styles" / "dark_mode.tex"
        )
        if dark_mode_file.exists():
            with open(dark_mode_file, "r", encoding="utf-8") as f:
                dark_mode_content = f.read()
            # Substitute colors from config env vars (DRY with config/*.yaml)
            color_subs = {
                "1E1E1E": os.getenv("SCITEX_WRITER_DARK_BG", "1E1E1E"),
                "D4D4D4": os.getenv("SCITEX_WRITER_DARK_FG", "D4D4D4"),
                "90C695": os.getenv("SCITEX_WRITER_DARK_LINK_INTERNAL", "90C695"),
                "87CEEB": os.getenv("SCITEX_WRITER_DARK_LINK_CITATION", "87CEEB"),
                "DEB887": os.getenv("SCITEX_WRITER_DARK_LINK_URL", "DEB887"),
            }
            for old_hex, new_hex in color_subs.items():
                dark_mode_content = dark_mode_content.replace(old_hex, new_hex)
            dark_mode_injection = (
                "\n" + DARK_MODE_SENTINEL + "\n" + dark_mode_content + "\n"
            )
        else:
            print(f"WARNING: Dark mode file not found: {dark_mode_file}")
            dark_mode_injection = ""

        # Idempotent: a repeated flatten (running the flattener again on content
        # that already carries the dark-mode block) must NOT stack a second copy
        # before \begin{document} -- that duplicated the override and, pre-fix,
        # surfaced as \REDENDS/\hlref-undefined and a stray \begin{document}.
        if DARK_MODE_SENTINEL in expanded_content:
            dark_mode_injection = ""

        if dark_mode_injection:
            # Inject dark mode styling before the REAL \begin{document}.
            # Anchor to a line-start match, first occurrence only: a plain
            # str.replace() also matched \begin{document} inside COMMENTS (e.g.
            # clew_presentation.tex's "overridable before \begin{document})"),
            # injecting the dark-mode block mid-preamble (before base defs ->
            # "\REDENDS undefined") and de-commenting the tail. A function
            # replacement keeps backslashes in the injection literal.
            expanded_content = re.sub(
                r"(?m)^([ \t]*)\\begin\{document\}",
                lambda m: dark_mode_injection + m.group(0),
                expanded_content,
                count=1,
            )

    # Inject the citation banner (banner-mode compile artifact) at the TOP of
    # page 1 -- right AFTER \begin{document}, before \maketitle -- so a red
    # "UNVERIFIED CITATIONS" box is impossible to miss. Idempotent: skip if the
    # banner sentinel is already present (a reflatten must not stack a copy).
    banner_file = base_tex.parent.parent / CITATION_BANNER_ARTIFACT
    if banner_file.is_file() and CITATION_BANNER_SENTINEL not in expanded_content:
        try:
            banner_tex = banner_file.read_text(encoding="utf-8")
        except OSError:
            banner_tex = ""
        if banner_tex.strip():
            expanded_content = re.sub(
                r"(?m)^([ \t]*)\\begin\{document\}",
                lambda m: m.group(0) + "\n" + banner_tex,
                expanded_content,
                count=1,
            )

    # Inject the OPT-IN per-page bottom-right signature footer before
    # \begin{document}. Enabled when EITHER the standalone opt-in
    # (`signature_footer`) OR the clew-presentation `signature` toggle is active
    # (redesign: one unified knob). DRY single-stamp: the SENTINEL guard inlines
    # the block AT MOST ONCE even when BOTH sources are on. DISTINCT from the
    # always-on pdfcreator metadata; skipped when the package stamp
    # (scitex_writer_version.tex) already draws its last-page footer.
    clew_signature_on = bool(_CLEW_SIGNATURE_TOGGLE_RE.search(expanded_content))
    if (signature_footer or clew_signature_on) and (
        not footer_already_present(expanded_content)
    ):
        styles_dir = base_tex.parent.parent / "00_shared" / "latex_styles"
        version = resolve_writer_version()
        footer_injection = build_footer_injection(styles_dir, version)
        if footer_injection:
            if verbose:
                src = "opt-in" if signature_footer else "clew signature toggle"
                print(f"Signature footer: enabled via {src} (v{version})")
            expanded_content = re.sub(
                r"(?m)^([ \t]*)\\begin\{document\}",
                lambda m: footer_injection + m.group(0),
                expanded_content,
                count=1,
            )

    # Inject the clew "Provenance marks" INTRO section near document start when
    # the clew `intro` toggle is active: anchor on \end{frontmatter}, else fall
    # back to just after \begin{document}. Idempotent via the sentinel; gated on
    # the toggle so it is a no-op for a non-clew doc (\clewIntro undefined there).
    if _CLEW_INTRO_TOGGLE_RE.search(expanded_content) and (
        CLEW_INTRO_SENTINEL not in expanded_content
    ):
        intro_injection = "\n" + CLEW_INTRO_SENTINEL + "\n\\clewIntro\n"
        if re.search(r"(?m)^([ \t]*)\\end\{frontmatter\}", expanded_content):
            anchor = r"(?m)^([ \t]*)\\end\{frontmatter\}"
        else:
            anchor = r"(?m)^([ \t]*)\\begin\{document\}"
        if verbose:
            print(f"Clew intro: injected (anchor {anchor})")
        expanded_content = re.sub(
            anchor,
            lambda m: m.group(0) + intro_injection,
            expanded_content,
            count=1,
        )

    expanded_content = label_words(expanded_content, base_tex.parent.parent)

    # Japanese, Chinese or Korean letters: XeLaTeX and a font for them, or one
    # sentence now instead of a PDF without them.
    try:
        expanded_content = prepare_cjk(
            expanded_content, Path.cwd(), document_dir=base_tex.parent
        )
    except CjkNotPossible as refusal:
        print(f"CJK-NOT-POSSIBLE: {refusal}", file=sys.stderr)
        return False
    # Greek letters and signs typed as text, which LaTeX's fonts do not have.
    expanded_content = prepare_symbols(expanded_content, Path.cwd())

    # Write output
    try:
        output_tex.parent.mkdir(parents=True, exist_ok=True)
        with open(output_tex, "w", encoding="utf-8") as f:
            f.write(expanded_content)

        if verbose:
            line_count = len(expanded_content.split("\n"))
            print(f"✓ Compiled: {line_count} lines")
            print(f"  Output: {output_tex}")

        # Record the build (#77). doc_type is derived from the
        # SCITEX_WRITER_DOC_TYPE env var that compile.sh sets.
        doc_type = os.getenv("SCITEX_WRITER_DOC_TYPE", "unknown")
        register_build(
            build_id, doc_type, output_tex, writer_version=resolve_writer_version()
        )

        return True

    except Exception as e:
        print(f"ERROR: Failed to write output: {e}")
        return False


def main():
    """Command-line interface."""
    import os

    parser = argparse.ArgumentParser(
        description="Compile TeX structure by expanding \\input{} commands"
    )
    parser.add_argument("base_tex", type=Path, help="Base TeX file")
    parser.add_argument("output_tex", type=Path, help="Output compiled TeX file")
    parser.add_argument("-q", "--quiet", action="store_true", help="Quiet mode")
    parser.add_argument("--float-placement", choices=("end", "inline"), default="end")
    parser.add_argument(
        "--dark-mode",
        action="store_true",
        help="Enable dark mode (black background, white text)",
    )
    parser.add_argument(
        "--tectonic-mode",
        action="store_true",
        help="Enable tectonic compatibility (disable incompatible packages)",
    )
    parser.add_argument(
        "--signature-footer",
        action="store_true",
        help="Inject the opt-in visible 'Compiled by scitex-writer v<version>' "
        "page footer (default OFF; also settable via "
        "SCITEX_WRITER_SIGNATURE_FOOTER / config.yaml)",
    )

    args = parser.parse_args()

    # Check environment variables if arguments not provided
    dark_mode = _resolve_dark_mode(args.dark_mode, args.base_tex)
    tectonic_mode = (
        args.tectonic_mode
        or os.getenv("SCITEX_WRITER_ENGINE", "") == "tectonic"
        or os.getenv("SCITEX_WRITER_SELECTED_ENGINE", "") == "tectonic"
    )
    # Project root holds ./config.yaml (same tier the _severity resolver reads).
    # It is base_tex's document-dir parent, matching _theme.read_config_theme.
    project_dir = args.base_tex.resolve().parent.parent
    signature_footer = resolve_signature_footer_enabled(
        args.signature_footer, project_dir
    )

    success = compile_tex_structure(
        base_tex=args.base_tex,
        output_tex=args.output_tex,
        verbose=not args.quiet,
        dark_mode=dark_mode,
        tectonic_mode=tectonic_mode,
        signature_footer=signature_footer,
        omit_word_count=os.getenv("SCITEX_WRITER_OMIT_WORD_COUNT") == "true",
        float_placement=args.float_placement,
    )

    exit(0 if success else 1)


if __name__ == "__main__":
    main()

# EOF
