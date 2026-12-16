#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/magazine/_bundle.py

"""Article bundle: load and validate (schema + cross references).

The JSON Schema (``schema/article-bundle.v1.schema.json``) is the single
source of truth for the shape. On top of it, :func:`validate_bundle` checks
what a schema cannot: ids are unique, every ``{{claim:..}}`` / ``[ID]`` /
``{{table:..}}`` / ``{{figure:..}}`` and every table cell names something the
bundle defines, rows are as wide as their columns, and figure files stay
inside the bundle directory and match their SHA-256.
"""

from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

SCHEMA_ID = "scitex-writer.article-bundle/v1"
SCHEMA_PATH = Path(__file__).parent / "schema" / "article-bundle.v1.schema.json"

#: Placeholders in markdown bodies.
CLAIM_VALUE = re.compile(r"\{\{claim:([A-Za-z][A-Za-z0-9_-]*)\}\}")
FLOAT_LINE = re.compile(r"^\{\{(table|figure):([A-Za-z][A-Za-z0-9_-]*)\}\}$")


class BundleError(ValueError):
    """The bundle is malformed; ``problems`` lists every finding."""

    def __init__(self, problems: list[str]):
        self.problems = list(problems)
        super().__init__("Invalid article bundle:\n- " + "\n- ".join(self.problems))


@lru_cache(maxsize=1)
def load_schema() -> dict:
    """The bundle JSON Schema (draft 2020-12)."""
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def load_bundle(path: str | Path) -> dict:
    """Read a bundle file (JSON, UTF-8); validation is :func:`validate_bundle`."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _schema_problems(bundle: Any) -> list[str]:
    from jsonschema import Draft202012Validator

    validator = Draft202012Validator(load_schema())
    problems = []
    for error in sorted(validator.iter_errors(bundle), key=lambda e: list(e.path)):
        where = "/".join(str(p) for p in error.absolute_path) or "(root)"
        problems.append(f"{where}: {error.message}")
    return problems


def _duplicates(ids: list[str]) -> set[str]:
    seen, dup = set(), set()
    for item in ids:
        (dup if item in seen else seen).add(item)
    return dup


def claim_refs(text: str, claim_ids: set[str]) -> set[str]:
    """Claim ids a markdown text uses, as ``{{claim:ID}}`` or ``[ID]``."""
    used = set(CLAIM_VALUE.findall(text))
    used |= {
        m
        for m in re.findall(r"\[([A-Za-z][A-Za-z0-9_-]*)\](?!\()", text)
        if m in claim_ids
    }
    return used


def resolve_inside(base_dir: Path, relative: str) -> Path:
    """``base_dir / relative`` -- refused if it leaves ``base_dir``."""
    base = Path(base_dir).resolve()
    target = (base / relative).resolve()
    if target != base and base not in target.parents:
        raise BundleError([f"{relative}: path leaves the bundle directory"])
    return target


def validate_bundle(bundle: Any, base_dir: str | Path | None = None) -> list[str]:
    """Every problem of ``bundle`` (empty list = valid).

    ``base_dir`` (the bundle file's directory) enables the figure file and
    hash checks; without it they are skipped.
    """
    problems = _schema_problems(bundle)
    if problems:
        return problems  # cross checks assume the schema's shape

    claims = {c["id"]: c for c in bundle.get("claims", [])}
    tables = {t["id"] for t in bundle.get("tables", [])}
    figures = {f["id"] for f in bundle.get("figures", [])}
    all_ids = (
        [c["id"] for c in bundle.get("claims", [])]
        + [t["id"] for t in bundle.get("tables", [])]
        + [f["id"] for f in bundle.get("figures", [])]
    )
    for dup in sorted(_duplicates(all_ids)):
        problems.append(f"id {dup!r} is defined more than once")

    texts = [("lead", bundle.get("lead", ""))] + [
        (f"sections/{i}", s["body"]) for i, s in enumerate(bundle["sections"])
    ]
    placed: list[str] = []
    for where, text in texts:
        for claim_id in CLAIM_VALUE.findall(text):
            if claim_id not in claims:
                problems.append(f"{where}: {{{{claim:{claim_id}}}}} names no claim")
        for line in text.splitlines():
            match = FLOAT_LINE.match(line.strip())
            if not match:
                if re.search(r"\{\{(table|figure):", line):
                    problems.append(
                        f"{where}: a {{{{table:..}}}}/{{{{figure:..}}}} placeholder must stand on its own line"
                    )
                continue
            kind, float_id = match.groups()
            if float_id not in (tables if kind == "table" else figures):
                problems.append(f"{where}: {{{{{kind}:{float_id}}}}} names no {kind}")
            elif where == "lead":
                problems.append(
                    f"lead: floats cannot be placed in the lead ({float_id})"
                )
            placed.append(float_id)
    for dup in sorted(_duplicates(placed)):
        problems.append(f"float {dup!r} is placed more than once")

    for i, table in enumerate(bundle.get("tables", [])):
        width = len(table["columns"])
        for r, row in enumerate(table["rows"]):
            if len(row) != width:
                problems.append(
                    f"tables/{i}/rows/{r}: {len(row)} cells for {width} columns"
                )
            for c, cell in enumerate(row):
                if (
                    isinstance(cell, dict)
                    and "claim" in cell
                    and cell["claim"] not in claims
                ):
                    problems.append(
                        f"tables/{i}/rows/{r}/{c}: claim {cell['claim']!r} is not defined"
                    )

    if base_dir is not None:
        for i, figure in enumerate(bundle.get("figures", [])):
            try:
                path = resolve_inside(Path(base_dir), figure["file"])
            except BundleError as error:
                problems.extend(f"figures/{i}/file: {p}" for p in error.problems)
                continue
            if not path.is_file():
                problems.append(f"figures/{i}/file: {figure['file']} not found")
            elif sha256_file(path) != figure["sha256"]:
                problems.append(
                    f"figures/{i}/sha256: {figure['file']} does not match its recorded hash"
                )
    return problems


def check_bundle(bundle: Any, base_dir: str | Path | None = None) -> dict:
    """:func:`validate_bundle`, raising :class:`BundleError` on any problem."""
    problems = validate_bundle(bundle, base_dir)
    if problems:
        raise BundleError(problems)
    return bundle


# EOF
