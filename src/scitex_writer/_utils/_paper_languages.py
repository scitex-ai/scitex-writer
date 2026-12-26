#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The languages of a paper, and where the texts of each one are.

``config.yaml`` names them (``languages: {original: en, others: [ja]}``). The
original stays where it is; ``languages/ja/`` mirrors the texts that differ.
"""

from __future__ import annotations

import re

import yaml

from ._workspace_files import UNREADABLE, WorkspaceFiles

FOLDER = "languages"
#: ja, pt-BR, zh-Hans, es-419. It becomes a folder name: nothing else is taken.
CODE = re.compile(r"[a-z]{2,3}(-[A-Z][a-z]{3})?(-([A-Z]{2}|[0-9]{3}))?")


def _is_code(name) -> bool:
    return isinstance(name, str) and bool(CODE.fullmatch(name))


def paper_languages(files: WorkspaceFiles) -> tuple[str, list[str]]:
    """``(original, others)``. What is no language code is left out."""
    try:
        text = files.read_text("config.yaml", errors="replace", inside=files.workspace)
        config = yaml.safe_load(text)
    except (*UNREADABLE, yaml.YAMLError):
        config = None
    named = config.get("languages") if isinstance(config, dict) else None
    named = named if isinstance(named, dict) else {}
    original = named.get("original")
    original = original if _is_code(original) else "en"
    others = named.get("others")
    others = [others] if isinstance(others, str) else others
    others = others if isinstance(others, list) else []
    codes = dict.fromkeys(code for code in others if _is_code(code))
    return original, [code for code in codes if code != original]


def in_language(path: str, language: str) -> str:
    """Where the text ``path`` of the original is in another language."""
    return f"{FOLDER}/{language}/{path}"


def without_language(path: str) -> tuple[str, str | None]:
    """``(path of the original, language)``; ``(path, None)`` for the original."""
    parts = path.split("/", 2)
    if len(parts) == 3 and parts[0] == FOLDER and _is_code(parts[1]):
        return parts[2], parts[1]
    return path, None


# EOF
