#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_update/_pristine.py

"""Refresh template-shipped content files the author never edited.

``<doc>/contents/`` is user content and update-project never overwrites it.
A few files there are template text the author rarely touches, though, and a
fix to that text (the word-count line printed "1 figures") reached only new
projects. A content file whose bytes are EXACTLY one of the defaults an
earlier release shipped is still template text, not the author's: replacing
it with the current default loses nothing. Any edit, even one character,
makes it the author's file and it is left alone. Every replaced file is
backed up first, like the style files.
"""

import hashlib
import shutil
from pathlib import Path

#: Content files refreshed when pristine, with the SHA-256 of every default an
#: earlier release shipped (from the template's git history). Add the previous
#: default's hash here whenever one of these files changes.
PRISTINE_CONTENT_DEFAULTS: dict[str, frozenset[str]] = {
    "01_manuscript/contents/wordcount.tex": frozenset(
        {
            "363412cf959fc714ea98470107a743c61469d93820a82eeb3136041b568a2bed",
            "0797bb736465cb20fb3676302246fededf550efe479080e437e3cfa0f745fb3c",
            "d3645913a98ee936e5a4ddc584ae5d04d1bd68922871898447546292bc8fc8be",
            "985995604c015adfcd46dfa1e5be609fbb7960d4f6b0615d29ca9059dfe7a859",
            "c3dfbe90f08f2d8730e8e69d94db508d066f8ef6ebea36c2232745e14a3d7146",
            "f9c43f604598aa9155e727f81bf2a5c77a0126cc46a4a069b5cad0b641731b10",
        }
    ),
    "02_supplementary/contents/wordcount.tex": frozenset(
        {
            "ba5ed842419b966498754c766f39f4ddaf22adc94f71bb25c8075f51efe07117",
            "db136c225ca93eaed8428a976c9de53648865f878f1f0fad065fc9e57a122306",
            "5627660a7e6738e091d62627bb185b5f888a23bf36036691ef6a232bc4f2263b",
            "6bf2cb5f75d8ca66ba874a7d35716d9b27fbd787503f37dcfa80d5f776ca29f6",
        }
    ),
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stale_pristine_contents(source_dir: Path, project_path: Path) -> list[str]:
    """Content files that still hold an earlier shipped default.

    A file counts only when the project's copy is byte-identical to a past
    default and the current template's copy differs from it.
    """
    stale = []
    for rel, old_defaults in PRISTINE_CONTENT_DEFAULTS.items():
        project_file = project_path / rel
        source_file = source_dir / rel
        if not (project_file.is_file() and source_file.is_file()):
            continue
        if project_file.is_symlink():
            continue
        current = _sha256(project_file)
        if current in old_defaults and current != _sha256(source_file):
            stale.append(rel)
    return stale


def refresh_pristine_contents(
    source_dir: Path, project_path: Path, backup_dir: Path, dry_run: bool
) -> list[str]:
    """Replace stale pristine content files with the current default.

    Returns the relative paths refreshed (or that would be, under dry_run).
    Each original is copied under ``backup_dir`` first.
    """
    stale = stale_pristine_contents(source_dir, project_path)
    if dry_run:
        return stale
    for rel in stale:
        backup = backup_dir / rel
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(project_path / rel, backup)
        shutil.copy2(source_dir / rel, project_path / rel)
    return stale


# EOF
