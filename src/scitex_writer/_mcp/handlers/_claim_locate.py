#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_claim_locate.py

"""Where a claim sits in the manuscript, and whether its output hash is current.

Pure file helpers of :mod:`._claim_store` (no store access): the first
``\\vclaim`` / ``\\clewval`` / ``\\clewmark`` / ``\\sclaim`` call site of a
claim, and the check that a given ``output_hash`` is the SHA-256 of the file
as it is now.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Dict, Iterator, Optional, Tuple

from ..._utils._workspace_files import UNREADABLE, WorkspaceFiles

#: The derived export, relative to the manuscript directory.
CLAIMS_FILE = "00_shared/claims.json"
#: Where claim call sites are searched for a claim's manuscript location.
_TEX_DIRS = (
    "01_manuscript/contents",
    "02_supplementary/contents",
    "03_revision/contents",
)
_TEX_COMMENT = re.compile(r"(?<!\\)%.*")
#: A document's style files (``<doc>/contents/latex_styles/``, often a copy of
#: ``00_shared/latex_styles/``) DEFINE the claim and citation macros
#: (``\clewval``, ``\clewcite``, ``\sclaim``): their ``{#1}`` and ``{ m }``
#: are macro parameters, never claim ids or cite keys.
_STYLE_DIR = "latex_styles"


def content_tex_texts(project_path: Path) -> Iterator[Tuple[Path, str]]:
    """``(path, text)`` of :func:`content_tex_files`, the project's own only."""
    files = WorkspaceFiles(project_path)
    for tex in content_tex_files(project_path):
        try:
            name = tex.relative_to(project_path)
            yield tex, files.read_text(name, errors="replace")
        except UNREADABLE:
            continue


def content_tex_files(project_path: Path) -> Iterator[Path]:
    """The ``.tex`` files of every document's contents, in search order.

    Manuscript, supplementary and revision (:data:`_TEX_DIRS`). Style files
    under any ``latex_styles`` directory are left out, whether a copy or a
    symbolic link. Every claim and citation scan walks the sources here.
    """
    for rel in _TEX_DIRS:
        base = Path(project_path) / rel
        if not base.is_dir():
            continue
        for tex in sorted(base.rglob("*.tex")):
            if _STYLE_DIR not in tex.relative_to(base).parts[:-1]:
                yield tex


# ---------------------------------------------------------------------------
# Location of the claim in the manuscript
# ---------------------------------------------------------------------------


def locate_in_tex(project_path: Path, claim_id: str) -> Tuple[Path, Optional[int]]:
    r"""First ``\vclaim[..]{claim_id}`` / ``\clewval{claim_id}`` /
    ``\clewmark{claim_id}{..}`` / ``\sclaim{claim_id}{..}{..}`` call site, else
    the export file itself.

    A claim may be registered before it is cited; it then anchors at
    ``00_shared/claims.json`` with no line until it is re-registered.
    """
    pattern = re.compile(
        r"\\(?:vclaim(?:\[[^\]]*\])?|clewval|clewmark|sclaim)\{"
        + re.escape(claim_id)
        + r"\}"
    )
    for tex, text in content_tex_texts(project_path):
        for lineno, line in enumerate(text.splitlines(), start=1):
            if pattern.search(_TEX_COMMENT.sub("", line)):
                return tex, lineno
    return project_path / CLAIMS_FILE, None


#: Any claim call site; group 1 is the claim id (same macros as locate_in_tex).
_CALL_SITE = re.compile(
    r"\\(?:vclaim(?:\[[^\]]*\])?|clewval|clewmark|sclaim)\{([^}]*)\}"
)


def index_call_sites(project_path: Path) -> Dict[str, Tuple[Path, int]]:
    r"""The first call site of EVERY claim id, from one pass over the sources.

    Same search order and rules as :func:`locate_in_tex` (comments skipped),
    for registering many claims without re-reading the manuscript per claim.
    Ids without a call site are absent; they anchor at ``CLAIMS_FILE``.
    """
    sites: Dict[str, Tuple[Path, int]] = {}
    for tex, text in content_tex_texts(project_path):
        for lineno, line in enumerate(text.splitlines(), start=1):
            for match in _CALL_SITE.finditer(_TEX_COMMENT.sub("", line)):
                sites.setdefault(match.group(1), (tex, lineno))
    return sites


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def hash_mismatch(given: str, path: Path) -> Optional[str]:
    if not path.is_file():
        return None
    want = given.lower().removeprefix("sha256:").strip()
    have = _sha256(path)
    if have == want or (len(want) >= 16 and have.startswith(want)):
        return None
    return (
        f"output_hash {given!r} does not match the current SHA-256 of "
        f"{path} ({have}). The value was computed from a different version of "
        "the file; re-run the pipeline or re-read the value before registering."
    )


__all__ = [
    "CLAIMS_FILE",
    "content_tex_files",
    "content_tex_texts",
    "hash_mismatch",
    "index_call_sites",
    "locate_in_tex",
]

# EOF
