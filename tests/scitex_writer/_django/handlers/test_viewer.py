"""``GET api/citation/<key>`` answers with what Clew recorded for the key.

Real requests against a real PostgreSQL claim store; no mocks.
"""

import json
import os
from pathlib import Path

import pytest

pytest.importorskip("django")
scitex_clew = pytest.importorskip("scitex_clew")
from django.test import RequestFactory  # noqa: E402

from scitex_writer._django import views  # noqa: E402

BIB = "@article{Known2020,\n  title = {A known paper},\n  year = {2020}\n}\n"


CHECKOUT = Path(__file__).resolve().parents[4]


def _records_in_the_checkout() -> dict:
    """Clew's files below the checkout, with the time each was written."""
    place = CHECKOUT / ".scitex" / "clew"
    return {path: path.stat().st_mtime_ns for path in sorted(place.rglob("*"))}


@pytest.fixture(autouse=True)
def _records_stay_in_the_test_folder(tmp_path):
    """Clew keeps a project's records where it is called: not in the checkout."""
    before, here = _records_in_the_checkout(), os.getcwd()
    os.chdir(tmp_path)
    try:
        yield
    finally:
        os.chdir(here)
    assert _records_in_the_checkout() == before


def _state(tmp_path, key: str) -> dict:
    (tmp_path / "00_shared").mkdir(exist_ok=True)
    endpoint = f"api/citation/{key}"
    request = RequestFactory().get(f"/{endpoint}?working_dir={tmp_path}")
    return json.loads(views.api_dispatch(request, endpoint).content)


def test_a_verified_entry_is_verified(tmp_path, clew_store):
    # Arrange
    scitex_clew.add_citation("Known2020", doi="10.1000/known", resolved=True)
    # Act
    answer = _state(tmp_path, "Known2020")
    # Assert
    assert (answer["state"], answer["doi"]) == ("VERIFIED", "10.1000/known")


def test_an_entry_clew_could_not_confirm_comes_with_the_reason(tmp_path, clew_store):
    # Arrange
    bib = tmp_path / "refs.bib"
    bib.write_text(BIB)
    scitex_clew.register_citations([{"key": "Known2020"}], [str(bib)])
    # Act
    answer = _state(tmp_path, "Known2020")
    # Assert
    assert (answer["state"], bool(answer["reason"])) == ("UNVERIFIED", True)


def test_a_key_without_a_record_is_unverifiable(tmp_path, clew_store):
    # Arrange
    key = "Nobody1999"
    # Act
    answer = _state(tmp_path, key)
    # Assert
    assert answer["state"] == "UNVERIFIABLE"
