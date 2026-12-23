#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/article/test__save.py

"""The save contract: request and answer shapes, and what goes with a deleted number."""

from __future__ import annotations

import pytest

from scitex_writer.article import _save, _tex
from scitex_writer.article._profile import resolve_profile

ID = _save.SAVE_SCHEMA_ID


@pytest.fixture
def request_():
    return {
        "schema": ID,
        "kind": "request",
        "bundle_id": "2027-01/overview",
        "base_version": "v3",
        "changes": [{"item": "sections/0", "text": "New text."}],
    }


ANSWERS = {
    "saved": {"schema": ID, "kind": "saved", "version": "v4", "removed_claims": []},
    "refused": {
        "schema": ID,
        "kind": "refused",
        "problems": [
            {"item": "sections/0", "token": "1.23", "reason": "No source has 1.23."}
        ],
    },
    "conflict": {
        "schema": ID,
        "kind": "conflict",
        "current_version": "v5",
        "reason": "Someone saved v5 meanwhile.",
    },
    "forbidden": {"schema": ID, "kind": "forbidden", "reason": "You can only read."},
}


def test_schema_file_is_a_valid_draft_2020_12_schema():
    # Arrange
    from jsonschema import Draft202012Validator
    from jsonschema.exceptions import SchemaError

    # Act
    try:
        Draft202012Validator.check_schema(_save.load_save_schema())
        error = None
    except SchemaError as caught:
        error = caught
    # Assert
    assert error is None


def test_request_for_a_text_of_the_bundle_is_valid(request_, bundle):
    # Arrange
    given = request_
    # Act
    problems = _save.validate_save_request(given, bundle)
    # Assert
    assert problems == []


@pytest.mark.parametrize("field", ["bundle_id", "base_version", "changes"])
def test_request_without_a_required_field_is_reported(request_, field):
    # Arrange
    del request_[field]
    # Act
    problems = _save.validate_save_request(request_)
    # Assert
    assert any(field in p for p in problems)


def test_request_that_names_a_user_is_reported(request_):
    # Arrange
    request_["user"] = "somebody-else"
    # Act
    problems = _save.validate_save_request(request_)
    # Assert
    assert any("user" in p for p in problems)


@pytest.mark.parametrize(
    "place", ["title", "sections", "sections/-1", "sections/01", "../lead", "lead\n"]
)
def test_request_for_something_that_is_no_text_is_reported(request_, place):
    # Arrange
    request_["changes"][0]["item"] = place
    # Act
    problems = _save.validate_save_request(request_)
    # Assert
    assert any(p.startswith("changes/0/item:") for p in problems)


def test_request_for_a_section_the_bundle_lacks_is_reported(request_, bundle):
    # Arrange
    request_["changes"][0]["item"] = "sections/99"
    # Act
    problems = _save.validate_save_request(request_, bundle)
    # Assert
    assert problems == ["changes/0/item: the bundle has no text at sections/99"]


def test_request_that_changes_a_text_twice_is_reported(request_):
    # Arrange
    request_["changes"].append({"item": "sections/0", "text": "Other text."})
    # Act
    problems = _save.validate_save_request(request_)
    # Assert
    assert problems == ["changes: sections/0 is changed more than once"]


@pytest.mark.parametrize("kind", sorted(ANSWERS))
def test_each_kind_of_answer_is_valid(request_, kind):
    # Arrange
    answer = ANSWERS[kind]
    # Act
    problems = _save.validate_save_answer(answer, request_)
    # Assert
    assert problems == []


@pytest.mark.parametrize("answer", [None, {}, "saved", {"kind": "ok"}])
def test_answer_of_no_known_kind_is_reported(answer):
    # Arrange
    given = answer
    # Act
    problems = _save.validate_save_answer(given)
    # Assert
    assert problems and problems[0].startswith("kind:")


def test_saved_answer_must_say_which_numbers_went():
    # Arrange
    answer = {k: v for k, v in ANSWERS["saved"].items() if k != "removed_claims"}
    # Act
    problems = _save.validate_save_answer(answer)
    # Assert
    assert any("removed_claims" in p for p in problems)


@pytest.mark.parametrize("field", ["item", "token", "reason"])
def test_refusal_must_name_text_number_and_reason(field):
    # Arrange
    problem = dict(ANSWERS["refused"]["problems"][0])
    del problem[field]
    # Act
    problems = _save.validate_save_answer({**ANSWERS["refused"], "problems": [problem]})
    # Assert
    assert any(field in p for p in problems)


def test_save_that_reuses_the_base_version_is_reported(request_):
    # Arrange
    answer = {**ANSWERS["saved"], "version": "v3"}
    # Act
    problems = _save.validate_save_answer(answer, request_)
    # Assert
    assert any(p.startswith("version:") for p in problems)


def test_conflict_with_the_base_version_itself_is_reported(request_):
    # Arrange
    answer = {**ANSWERS["conflict"], "current_version": "v3"}
    # Act
    problems = _save.validate_save_answer(answer, request_)
    # Assert
    assert any(p.startswith("current_version:") for p in problems)


def test_refusal_of_a_text_that_was_not_sent_is_reported(request_):
    # Arrange
    problem = {**ANSWERS["refused"]["problems"][0], "item": "lead"}
    # Act
    problems = _save.validate_save_answer(
        {**ANSWERS["refused"], "problems": [problem]}, request_
    )
    # Assert
    assert problems == ["problems/0/item: lead was not in the request"]


@pytest.fixture
def small():
    """Two claims: F01 in the text only, F02 in the text and in a table."""
    return {
        "lead": "Lead.",
        "sections": [{"heading": "H", "body": "{{claim:F01}} and 97.8[F02]."}],
        "claims": [{"id": "F01"}, {"id": "F02"}],
        "tables": [
            {
                "id": "T1",
                "caption": "C",
                "columns": [{"label": "A"}, {"label": "B"}],
                "rows": [["a", {"claim": "F02"}]],
            }
        ],
    }


@pytest.mark.parametrize(
    "text, gone",
    [
        ("{{claim:F01}} moved, 97.8[F02].", []),
        ("Only 97.8[F02].", ["F01"]),
        ("{{claim:F01}} alone.", []),  # F02 is still in the table
        ("No number.", ["F01"]),
    ],
)
def test_removed_claims_are_those_used_nowhere_any_more(small, text, gone):
    # Arrange
    changes = [{"item": "sections/0", "text": text}]
    # Act
    removed = _save.removed_claims(small, changes)
    # Assert
    assert removed == gone


def _put(bundle, place, marker):
    """``marker`` written at ``place`` of the sample; the text of section 0 lost it."""
    where = bundle
    for key in place[:-1]:
        where = where[key]
    where[place[-1]] = marker


PLACES = [
    ("title",),
    ("subtitle",),
    ("category",),
    ("lead",),
    ("sections", 0, "heading"),
    ("sections", 1, "body"),
    ("tables", 0, "caption"),
    ("tables", 0, "source"),
    ("tables", 0, "note"),
    ("tables", 0, "columns", 0, "label"),
    ("tables", 0, "rows", 0, 0),
    ("figures", 0, "caption"),
    ("figures", 0, "source"),
    ("figures", 0, "note"),
]


@pytest.fixture
def extra(bundle):
    """The sample with one more claim, used in the text of section 0 only."""
    bundle["claims"].append({**bundle["claims"][0], "id": "X99"})
    bundle["sections"][0]["body"] += "\n\n{{claim:X99}}"
    return bundle


@pytest.mark.parametrize("place", PLACES, ids=lambda p: "/".join(map(str, p)))
def test_a_number_still_typeset_elsewhere_is_not_removed(extra, place):
    # Arrange
    _put(extra, place, "{{claim:X99}}")
    extra["sections"][0]["body"] = extra["sections"][0]["body"].replace(
        "{{claim:X99}}", ""
    )
    typeset = r"\stxclaim{X99}" in _tex.build_tex(extra, resolve_profile("paper"))
    extra["sections"][0]["body"] += "{{claim:X99}}"
    gone = [{"item": "sections/0", "text": "No number."}]
    # Act
    removed = _save.removed_claims(extra, gone)
    # Assert
    assert (typeset, "X99" in removed) == (True, False)


def test_a_number_used_in_no_other_place_is_removed(extra):
    # Arrange
    changes = [{"item": "sections/0", "text": "No number."}]
    # Act
    removed = _save.removed_claims(extra, changes)
    # Assert
    assert "X99" in removed


def test_text_beyond_the_limit_is_reported(request_):
    # Arrange
    request_["changes"][0]["text"] = "x" * 200_001
    # Act
    problems = _save.validate_save_request(request_)
    # Assert
    assert any(p.startswith("changes/0/text:") for p in problems)


def test_every_text_and_list_of_the_contract_has_a_limit():
    # Arrange
    open_ended, todo = [], [("$defs", _save.load_save_schema()["$defs"])]
    # Act
    while todo:
        where, node = todo.pop()
        if isinstance(node, dict):
            kinds = (
                node.get("type")
                if isinstance(node.get("type"), list)
                else [node.get("type")]
            )
            if (
                "string" in kinds
                and "maxLength" not in node
                and "{0,63}" not in node.get("pattern", "")
            ) or ("array" in kinds and "maxItems" not in node):
                open_ended.append(where)
            todo += [(f"{where}/{key}", value) for key, value in node.items()]
    # Assert
    assert open_ended == []


def test_a_number_moved_to_another_text_is_not_removed(small):
    # Arrange
    changes = [
        {"item": "sections/0", "text": "97.8[F02]."},
        {"item": "lead", "text": "Lead with {{claim:F01}}."},
    ]
    # Act
    removed = _save.removed_claims(small, changes)
    # Assert
    assert removed == []


# EOF
