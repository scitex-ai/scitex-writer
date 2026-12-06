#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_citation_sources.py
# Purpose: WHAT the citation gates read -- the \cite keys in the manuscript
#          sources and the bibliography bibtex actually reads. Shared by
#          check_citations.py (stub gate) and check_citation_trust.py (trust
#          check); split out of check_citations.py so both resolve the same
#          tex and bib. Self-contained: stdlib only.

import glob
import os
import re
from pathlib import Path

# Citation commands whose {..} argument holds comma-separated cite keys.
_CITE_CMD = (
    r"\\(?:cite|citep|citet|citeauthor|citeyear|citeyearpar|citealt|citealp|"
    r"citenum|Cite|Citep|Citet|Citeauthor|parencite|Parencite|textcite|"
    r"Textcite|autocite|Autocite|footcite|fullcite|smartcite)"
)
# Optional [..] pre/post-notes, then the mandatory {key,key,...}.
_CITE_RE = re.compile(_CITE_CMD + r"\s*(?:\[[^\]]*\]\s*){0,2}\{([^}]*)\}")

# Directories whose .tex is never built, skipped when the source set falls back
# to scanning the project: retired sources kept for reference (legacy/),
# versioned snapshots (paths.archive_dir, ./0N_*/archive), and build output.
_NON_SOURCE_DIRS = frozenset(
    {"legacy", "archive", "logs", "builds", "export", "_minted", ".git"}
)

# The flattened documents the engine writes (config paths.compiled_tex). They
# are OUTPUT: scanned as if they were sources, a new project's gate read the
# template's own build and reported the template's citations, not the author's.
_COMPILED_OUTPUTS = frozenset(
    {
        "01_manuscript/manuscript.tex",
        "02_supplementary/supplementary.tex",
        "03_revision/revision.tex",
    }
)

# \bibliography{a,b} (bibtex) and \addbibresource{a.bib} (biblatex).
_BIB_CMD_RE = re.compile(r"\\(?:bibliography|addbibresource)\s*\{([^}]*)\}")

# Conventional fallbacks, tried (and symlink-resolved) when no \bibliography
# command is found in the tex. contents/bibliography.bib is the compile-tree
# entry point and is typically a symlink into the real (possibly legacy) bib.
_FALLBACK_BIBS = (
    "01_manuscript/contents/bibliography.bib",
    "00_shared/bib_files/bibliography.bib",
)


def _strip_tex_comments(tex):
    r"""Drop LaTeX line comments so a commented-out \cite is not counted.

    A percent is a comment start unless escaped (\%). Keep everything before an
    unescaped %.
    """
    out = []
    for line in tex.splitlines():
        idx = 0
        cut = None
        while idx < len(line):
            ch = line[idx]
            if ch == "\\":
                idx += 2  # skip escaped char (covers \%)
                continue
            if ch == "%":
                cut = idx
                break
            idx += 1
        out.append(line if cut is None else line[:cut])
    return "\n".join(out)


def extract_cited_keys(tex):
    r"""Return the set of cite keys referenced by \cite-family commands in tex.

    Commented-out citations are ignored. Whitespace and empty keys are dropped,
    and so are macro parameter placeholders: ``\\cite{#1}`` inside a
    ``\\newcommand`` body names the macro's argument, not a bibliography key
    (``#`` is BibTeX's concatenation operator and never part of a real key).
    """
    keys = set()
    for group in _CITE_RE.findall(_strip_tex_comments(tex)):
        for raw in group.split(","):
            key = raw.strip()
            if key and "#" not in key:
                keys.add(key)
    return keys


def iter_bib_entries(bib_text):
    """Yield (cite_key, fields_dict) for each @type{key, ...} entry.

    A dependency-free scanner: finds each ``@type{key,`` header, then captures
    the entry body by brace balancing. Field values are read for both
    ``field = {value}`` and ``field = "value"`` forms. Keys and field names are
    matched case-insensitively (BibTeX is case-insensitive on both).
    """
    header = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", re.IGNORECASE)
    for m in header.finditer(bib_text):
        entry_type = m.group(1).lower()
        if entry_type in ("comment", "string", "preamble"):
            continue
        cite_key = m.group(2).strip()
        # Capture the body by brace balancing from the opening '{'.
        open_brace = bib_text.index("{", m.start())
        depth = 0
        i = open_brace
        while i < len(bib_text):
            c = bib_text[i]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        body = bib_text[open_brace + 1 : i]
        yield cite_key, _parse_fields(body)


def _parse_fields(body):
    """Parse ``name = {value}`` / ``name = "value"`` pairs from an entry body."""
    fields = {}
    field_re = re.compile(
        r"(\w+)\s*=\s*(?:\{(.*?)\}|\"(.*?)\")", re.IGNORECASE | re.DOTALL
    )
    for fm in field_re.finditer(body):
        name = fm.group(1).lower()
        value = fm.group(2) if fm.group(2) is not None else (fm.group(3) or "")
        fields[name] = value.strip()
    return fields


def _load_text(paths):
    """Concatenate the text of every existing path in ``paths``."""
    chunks = []
    for p in paths:
        try:
            chunks.append(Path(p).read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
    return "\n".join(chunks)


def _is_buildable_source(path, project_dir):
    """False for a .tex that is never compiled (see _NON_SOURCE_DIRS).

    Only the directories BELOW the project root count, so a project that itself
    lives under e.g. ~/archive/ is still scanned. ``*_diff.tex`` (latexdiff
    output) is excluded too: it carries both the old and the new citations.
    """
    rel = Path(path).relative_to(project_dir)
    if any(part in _NON_SOURCE_DIRS for part in rel.parts[:-1]):
        return False
    return not rel.name.endswith("_diff.tex")


def _is_compiled_output(path, project_dir, env_tex=""):
    """True for a flattened document the engine WRITES (see _COMPILED_OUTPUTS)."""
    rel = Path(path).relative_to(project_dir).as_posix()
    if rel in _COMPILED_OUTPUTS:
        return True
    return bool(env_tex) and Path(path).resolve() == Path(env_tex).resolve()


def _is_current(compiled, sources):
    """True when ``compiled`` is at least as new as every source .tex.

    The gates run BEFORE this run's flattening, so the compiled document on
    disk is the PREVIOUS build -- or, in a new project, the template's own
    build. Once a source has been edited after it, its citations are no longer
    the manuscript's.
    """
    built = Path(compiled).stat().st_mtime
    return all(Path(s).stat().st_mtime <= built for s in sources)


def _resolve_tex_paths(project_dir, tex_args, environ=None):
    """Resolve the tex sources to scan for citations.

    Precedence: explicit --tex args (globs allowed) > SCITEX_WRITER_COMPILED_TEX
    env, ONLY while it is current (no source newer than it) > every buildable
    *.tex under the project. The source scan skips legacy/, archive/, logs/,
    ... latexdiff output, and the compiled documents themselves (a stale
    manuscript.tex carries the template's / previous build's citations).
    Returns a sorted list. ``environ`` defaults to ``os.environ``.
    """
    if tex_args:
        found = []
        for pat in tex_args:
            found.extend(sorted(glob.glob(pat)))
        return found
    env = os.environ if environ is None else environ
    env_tex = (env.get("SCITEX_WRITER_COMPILED_TEX") or "").strip()
    project_dir = Path(project_dir)
    sources = sorted(
        str(p)
        for p in project_dir.rglob("*.tex")
        if _is_buildable_source(p, project_dir)
        and not _is_compiled_output(p, project_dir, env_tex)
    )
    if env_tex and Path(env_tex).is_file() and _is_current(env_tex, sources):
        return [env_tex]
    return sources


def _resolve_one_bib(raw, base_dirs):
    """Resolve a single \\bibliography argument to a real, existing file.

    Tries the argument (with and without a .bib suffix) under each base dir, and
    returns the FIRST that exists -- symlink-resolved (Path.resolve follows the
    whole chain, so contents/bibliography.bib -> ... -> the real enriched bib).
    Returns None if nothing resolves.
    """
    candidates = [raw]
    if not raw.lower().endswith(".bib"):
        candidates.append(raw + ".bib")
    for base in base_dirs:
        for cand in candidates:
            p = (base / cand) if not os.path.isabs(cand) else Path(cand)
            if p.is_file():
                return p.resolve()
    return None


def resolve_bib_paths(project_dir, tex_paths, bib_arg):
    r"""Resolve the bibliography file(s) that bibtex actually reads.

    The compile tree points \cite resolution at whatever
    ``\bibliography{}`` / ``\addbibresource{}`` names -- and in real projects
    that is a SYMLINK (e.g. contents/bibliography.bib -> a legacy enriched bib),
    NOT necessarily 00_shared. So we parse the bib command from the tex, resolve
    its path relative to the tex file (then the project root), and follow the
    symlink. Precedence: explicit --bib > \bibliography targets from the tex >
    conventional fallbacks. All results are symlink-resolved and de-duplicated.
    """
    if bib_arg:
        p = Path(bib_arg)
        return [p.resolve()] if p.is_file() else []

    project_dir = Path(project_dir)
    resolved = []
    seen = set()

    def _add(path):
        if path is not None and path not in seen:
            seen.add(path)
            resolved.append(path)

    for tex in tex_paths:
        tex_dir = Path(tex).resolve().parent
        text = _load_text([tex])
        for m in _BIB_CMD_RE.finditer(text):
            for raw in m.group(1).split(","):
                raw = raw.strip()
                if raw:
                    _add(_resolve_one_bib(raw, [tex_dir, project_dir]))

    if not resolved:
        for fb in _FALLBACK_BIBS:
            _add(_resolve_one_bib(fb, [project_dir]))
    return resolved

# EOF
