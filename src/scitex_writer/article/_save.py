#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/article/_save.py

"""The save contract of an article bundle: shape of the request and the answer.

An application owns its bundles. When a user changes a bundle's text in
Writer, Writer sends a *request* (bundle id, base version, changed texts) and
the application *answers*: ``saved`` (a new version), ``refused`` (which text,
which number, why), ``conflict`` (the base version is no longer current) or
``forbidden`` (this user may not edit this bundle). The JSON Schema
(``schema/article-bundle-save.v1.schema.json``) is the single source of truth
for the shape; the functions here add what a schema cannot check.

These checks do not decide whether a text may be saved. Whether the sourced
numbers are unchanged, and whether the user may edit, is for the application
to check, on the server, on every save. The request does not carry the user:
the host passes the signed-in user, a browser cannot claim to be one.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from ._bundle import claim_refs

SAVE_SCHEMA_ID = "scitex-writer.article-bundle-save/v1"
SAVE_SCHEMA_PATH = (
    Path(__file__).parent / "schema" / "article-bundle-save.v1.schema.json"
)


@lru_cache(maxsize=1)
def load_save_schema() -> dict:
    """The save contract's JSON Schema (draft 2020-12)."""
    return json.loads(SAVE_SCHEMA_PATH.read_text(encoding="utf-8"))


def _problems(document: Any, definition: str) -> list[str]:
    from jsonschema import Draft202012Validator

    schema = {**load_save_schema(), "$ref": f"#/$defs/{definition}"}
    del schema["oneOf"]
    found = Draft202012Validator(schema).iter_errors(document)
    return [
        f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}"
        for e in sorted(found, key=lambda e: [str(p) for p in e.absolute_path])
    ]


def bundle_texts(bundle: dict) -> dict[str, str]:
    """The texts a user can change, by place: ``lead`` and ``sections/<i>``."""
    texts = {"lead": bundle["lead"]} if "lead" in bundle else {}
    texts.update(
        (f"sections/{i}", section["body"])
        for i, section in enumerate(bundle["sections"])
    )
    return texts


def validate_save_request(request: Any, bundle: dict | None = None) -> list[str]:
    """Every problem of a save request (empty list = well formed).

    With ``bundle`` (the base version), each changed place must exist in it.
    """
    problems = _problems(request, "request")
    if problems:
        return problems
    places = [change["item"] for change in request["changes"]]
    for place in sorted({p for p in places if places.count(p) > 1}):
        problems.append(f"changes: {place} is changed more than once")
    if bundle is not None:
        known = bundle_texts(bundle)
        problems += [
            f"changes/{i}/item: the bundle has no text at {place}"
            for i, place in enumerate(places)
            if place not in known
        ]
    return problems


def validate_save_answer(answer: Any, request: dict | None = None) -> list[str]:
    """Every problem of an application's answer (empty list = well formed).

    With ``request``, the answer must fit it: a save and a conflict name another
    version than the base, and a refusal names only texts that were sent.
    """
    kinds = ("saved", "refused", "conflict", "forbidden")
    kind = answer.get("kind") if isinstance(answer, dict) else None
    if kind not in kinds:
        return [f"kind: {kind!r} is not one of {', '.join(kinds)}"]
    problems = _problems(answer, kind)
    if problems or request is None:
        return problems
    base = request["base_version"]
    if kind == "saved" and answer["version"] == base:
        problems.append("version: a save must make a new version, not reuse the base")
    if kind == "conflict" and answer["current_version"] == base:
        problems.append("current_version: is the base version, so there is no conflict")
    if kind == "refused":
        sent = {change["item"] for change in request["changes"]}
        problems += [
            f"problems/{i}/item: {problem['item']} was not in the request"
            for i, problem in enumerate(answer["problems"])
            if problem["item"] not in sent
        ]
    return problems


def _used_claims(bundle: dict, texts: dict[str, str]) -> set[str]:
    """Ids of the claims typeset anywhere in ``bundle`` with ``texts`` in place.

    These are the places ``_tex.py`` sets with ``inline``; a test holds the two
    together, place by place.
    """
    ids = {claim["id"] for claim in bundle.get("claims", [])}
    tables = bundle.get("tables", [])
    words = [*texts.values()]
    words += [bundle.get(key, "") for key in ("title", "subtitle", "category")]
    words += [section["heading"] for section in bundle["sections"]]
    words += [column["label"] for table in tables for column in table["columns"]]
    for item in [*tables, *bundle.get("figures", [])]:
        words += [item.get(key, "") for key in ("caption", "source", "note")]
    used = set()
    for cell in (cell for table in tables for row in table["rows"] for cell in row):
        if isinstance(cell, dict) and "claim" in cell:
            used.add(cell["claim"])  # its text is printed as it stands
        elif cell is not None:
            words.append(cell["text"] if isinstance(cell, dict) else str(cell))
    return used.union(*(claim_refs(text, ids) for text in words)) & ids


def removed_claims(bundle: dict, changes: list[dict]) -> list[str]:
    """Sourced numbers ``bundle`` uses that it no longer uses after ``changes``.

    A number that a table, a caption or another text still uses is not removed.
    """
    before = bundle_texts(bundle)
    after = {**before, **{change["item"]: change["text"] for change in changes}}
    return sorted(_used_claims(bundle, before) - _used_claims(bundle, after))


# EOF
