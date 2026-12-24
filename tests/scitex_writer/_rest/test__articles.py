#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: src/scitex_writer/_rest/_articles.py

"""``POST /api/v1/writer/articles`` through the real SDK serving path.

The handler validates the bundle and the uploaded figures, builds the XeLaTeX
source in the requested layout profile, and queues it on the compile pool
with ``program: xelatex``; these tests read what lands in the queue.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

from django.test import Client

from scitex_writer import article
from scitex_writer._rest import _pool

from ._support import beat

ARTICLES = "/api/v1/writer/articles"
SAMPLE = Path(article.__file__).parent / "examples" / "sample-ja"


def _body(**extra) -> dict:
    bundle = json.loads((SAMPLE / "article.json").read_text(encoding="utf-8"))
    figure = SAMPLE / "figures" / "production.png"
    return {
        "bundle": bundle,
        "files": [
            {
                "path": "figures/production.png",
                "content_base64": base64.b64encode(figure.read_bytes()).decode(),
            }
        ],
        **extra,
    }


def _post(body, key="a1"):
    return Client().post(
        ARTICLES,
        json.dumps(body),
        content_type="application/json",
        HTTP_IDEMPOTENCY_KEY=key,
    )


def _queued_tex(spool, response) -> str:
    job_id = response.json()["job"]["id"]
    return (spool / "public" / "queued" / job_id / "src" / "article.tex").read_text(
        encoding="utf-8"
    )


def test_article_is_queued_as_a_xelatex_job(spool):
    # Arrange
    beat(spool)
    # Act
    response = _post(_body())
    # Assert
    record = _pool.find_job(spool, response.json()["job"]["id"])[1]
    assert (response.status_code, record["program"], record["main"]) == (
        202,
        "xelatex",
        "article.tex",
    )


def test_bundle_profile_is_used_by_default(spool):
    # Arrange
    beat(spool)
    # Act
    response = _post(_body())
    # Assert
    assert "twocolumn]{scitex-article}" in _queued_tex(spool, response)


def test_profile_param_selects_a_builtin_profile(spool):
    # Arrange
    beat(spool)
    # Act
    response = _post(_body(profile="paper"))
    # Assert
    assert "onecolumn]{scitex-article}" in _queued_tex(spool, response)


def test_profile_spec_param_is_an_inline_profile(spool):
    # Arrange
    beat(spool)
    spec = {"extends": "magazine", "accent_color": "8B1A1A"}
    # Act
    response = _post(_body(profile_spec=spec))
    # Assert
    assert r"\stxarticleaccent{8B1A1A}" in _queued_tex(spool, response)


def test_unknown_profile_is_a_400(spool):
    # Arrange
    beat(spool)
    # Act
    response = _post(_body(profile="monthly"))
    # Assert
    assert (response.status_code, response.json()["code"]) == (
        400,
        "writer.invalid_bundle",
    )


def test_figure_that_does_not_match_its_hash_is_a_400(spool):
    # Arrange
    beat(spool)
    body = _body()
    body["files"][0]["content_base64"] = base64.b64encode(b"not the figure").decode()
    # Act
    response = _post(body)
    # Assert
    assert response.status_code == 400


def test_invalid_bundle_is_a_400(spool):
    # Arrange
    beat(spool)
    body = _body()
    body["bundle"]["sections"] = []
    # Act
    response = _post(body)
    # Assert
    assert (response.status_code, response.json()["code"]) == (
        400,
        "writer.invalid_bundle",
    )


# EOF
