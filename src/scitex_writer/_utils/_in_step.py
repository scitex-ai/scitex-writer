"""What people changed in a language that the original (SSOT) has not got yet.

For each text of a language one pair is kept: the text, and the original's text,
as they were when an agent last brought them in step. What waits is the
difference to them. The pairs lie in the paper itself, ``languages/.in-step/``,
so that the next machine knows them too.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from typing import Optional

from scitex_sdk.file_versions import NO_FILE, FileChanged

from ._paper_languages import (
    FOLDER,
    has_text,
    in_language,
    is_own,
    paper_languages,
)
from ._workspace_files import UNREADABLE, WorkspaceFiles

PAIRS = f"{FOLDER}/.in-step"
_FOLDERS = (
    "00_shared",
    "01_manuscript/contents",
    "02_supplementary/contents",
    "03_revision/contents",
)


@dataclass(frozen=True)
class Waiting:
    """One text of one language that is not in step with the original.

    ``side``: ``language`` (a person changed it), ``original`` (that went on, the
    language did not), ``both``, or ``unknown`` (they were never compared). The
    changes are paragraphs: ``{"before": ..., "after": ...}``.
    """

    language: str
    path: str
    side: str
    version: str
    original_version: str
    in_language: list
    in_original: list

    def to_dict(self) -> dict:
        return asdict(self)


def changed_paragraphs(before: str, after: str) -> list[dict]:
    """The paragraphs that differ, in the order of the text."""
    old, new = _paragraphs(before), _paragraphs(after)
    return [
        {"before": "\n\n".join(old[a:b]), "after": "\n\n".join(new[c:d])}
        for what, a, b, c, d in SequenceMatcher(None, old, new, False).get_opcodes()
        if what != "equal"
    ]


def _paragraphs(text: str) -> list[str]:
    parts, lines = [], []
    for line in [*text.splitlines(), ""]:
        if line.strip():
            lines.append(line.rstrip())
        elif lines:
            parts.append("\n".join(lines))
            lines = []
    return parts


def waiting(files: WorkspaceFiles) -> list[Waiting]:
    """Every text that is not in step. One without any words yet is none."""
    found = []
    for language in paper_languages(files)[1]:
        for folder in _FOLDERS:
            for name in files.names(in_language(folder, language), "*.tex"):
                one = _compare(files, language, f"{folder}/{name}")
                if one:
                    found.append(one)
    return found


def _compare(files: WorkspaceFiles, language: str, path: str) -> Optional[Waiting]:
    own = in_language(path, language)
    if not is_own(files, own):
        return None
    try:
        text, version = files.read_versioned(own, inside=files.workspace)
        original, original_version = _original(files, path)
    except UNREADABLE:
        return None
    if not has_text(text):
        return None
    pair = _pair(files, language, path)
    if pair is None and original_version == NO_FILE:
        pair = {"language": "", "original": ""}
    if pair is None:
        return Waiting(language, path, "unknown", version, original_version, [], [])
    here = changed_paragraphs(pair["language"], text)
    there = changed_paragraphs(pair["original"], original)
    if not here and not there:
        return None
    side = "both" if here and there else "language" if here else "original"
    return Waiting(language, path, side, version, original_version, here, there)


def _original(files: WorkspaceFiles, path: str) -> tuple[str, str]:
    """Without words when only the language has this section so far."""
    try:
        return files.read_versioned(path, inside=files.workspace)
    except FileNotFoundError:
        return "", NO_FILE


def _pair(files: WorkspaceFiles, language: str, path: str) -> Optional[dict]:
    try:
        pair = json.loads(files.read_text(_place(language, path), inside=files.workspace))
    except (*UNREADABLE, ValueError):
        return None
    whole = isinstance(pair, dict) and all(
        isinstance(pair.get(side), str) for side in ("language", "original")
    )
    return pair if whole else None


def _place(language: str, path: str) -> str:
    return f"{PAIRS}/{language}/{path}.json"


def mark_in_step(
    files: WorkspaceFiles, language: str, path: str, version: str, original_version: str
) -> None:
    """Both texts say the same, as they were when they had these versions.

    Raises ``FileChanged`` when one of them has another version now: what a
    person wrote meanwhile would be taken for carried over.
    """
    if language not in paper_languages(files)[1]:
        raise ValueError(f"the paper has no language {language!r}")
    texts = {}
    for side, name, expected in (
        ("language", in_language(path, language), version),
        ("original", path, original_version),
    ):
        texts[side], current = files.read_versioned(name, inside=files.workspace)
        if current != expected:
            raise FileChanged(current, expected=expected, path=name)
    _keep(files, language, path, texts)


def begin_from_original(files: WorkspaceFiles, language: str, path: str) -> None:
    """The author's own version begins as a copy of the original."""
    if _pair(files, language, path) is None:
        text = files.read_text(path, inside=files.workspace)
        _keep(files, language, path, {"language": text, "original": text})


def _keep(files: WorkspaceFiles, language: str, path: str, texts: dict) -> None:
    data = json.dumps(texts, ensure_ascii=False, indent=1) + "\n"
    files.save(_place(language, path), data.encode(), inside=files.workspace)


# EOF
