#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/article/test__profile.py

"""Layout profiles: where they come from and which one wins.

Precedence of the profile FILE: project > user > package. Precedence of the
profile NAME: argument > bundle > config (project > user) > env > ``paper``.
Real files in tmp dirs; ``SCITEX_DIR`` points the user scope at one.
"""

from __future__ import annotations

import pytest

from scitex_writer.article import _profile

from .conftest import set_env


@pytest.fixture()
def user(user_scope) -> dict:
    """The private user scope ($SCITEX_DIR/writer, see conftest)."""
    return {"scope": user_scope}


def _error(call) -> str:
    """The ProfileError message ``call()`` raises ("" if none)."""
    try:
        call()
    except _profile.ProfileError as error:
        return str(error)
    return ""


@pytest.fixture()
def project(tmp_path) -> dict:
    """A project root with an empty .scitex/writer/profiles."""
    root = tmp_path / "proj"
    (root / ".scitex" / "writer" / "profiles").mkdir(parents=True)
    return {"root": root, "scope": root / ".scitex" / "writer"}


def _write(path, text):
    path.write_text(text, encoding="utf-8")
    return path


def test_default_profile_is_paper(user, project):
    # Arrange
    # Act
    resolved = _profile.resolve_profile(project_root=project["root"])
    # Assert
    assert (resolved["name"], resolved["page"]["columns"]) == ("paper", 1)


def test_magazine_ships_built_in(user, project):
    # Arrange
    # Act
    resolved = _profile.resolve_profile("magazine", project_root=project["root"])
    # Assert
    assert (resolved["page"]["columns"], resolved["accent_color"]) == (2, "1F3A5F")


def test_every_profile_is_complete_over_paper(user, project):
    # Arrange
    _write(project["scope"] / "profiles" / "tiny.yaml", "accent_color: '112233'\n")
    # Act
    resolved = _profile.resolve_profile("tiny", project_root=project["root"])
    # Assert
    assert (resolved["accent_color"], resolved["page"]["font_size"]) == (
        "112233",
        "11pt",
    )


def test_project_profile_overrides_user_profile(user, project):
    # Arrange
    _write(user["scope"] / "profiles" / "house.yaml", "accent_color: '111111'\n")
    _write(project["scope"] / "profiles" / "house.yaml", "accent_color: '222222'\n")
    # Act
    resolved = _profile.resolve_profile("house", project_root=project["root"])
    # Assert
    assert resolved["accent_color"] == "222222"


def test_user_profile_overrides_package_profile(user, project):
    # Arrange
    _write(
        user["scope"] / "profiles" / "magazine.yaml",
        "extends: magazine\naccent_color: '333333'\n",
    )
    # Act
    resolved = _profile.resolve_profile("magazine", project_root=project["root"])
    # Assert
    assert resolved["accent_color"] == "333333"


def test_extending_its_own_name_continues_one_scope_down(user, project):
    # Arrange
    _write(
        project["scope"] / "profiles" / "magazine.yaml",
        "extends: magazine\nheadings: {numbered: false}\n",
    )
    # Act
    resolved = _profile.resolve_profile("magazine", project_root=project["root"])
    # Assert
    assert (resolved["page"]["columns"], resolved["headings"]) == (
        2,
        {"numbered": False, "rule": True},
    )


def test_project_config_selects_the_profile(user, project):
    # Arrange
    _write(
        project["scope"] / "profiles" / "monthly.yaml",
        "extends: magazine\naccent_color: '8B1A1A'\n",
    )
    _write(project["scope"] / "config.yaml", "article_profile: monthly\n")
    # Act
    resolved = _profile.resolve_profile(project_root=project["root"])
    # Assert
    assert (
        resolved["name"],
        resolved["page"]["columns"],
        resolved["accent_color"],
    ) == ("monthly", 2, "8B1A1A")


def test_project_config_overrides_user_config(user, project):
    # Arrange
    _write(user["scope"] / "config.yaml", "article_profile: paper\n")
    _write(project["scope"] / "config.yaml", "article_profile: magazine\n")
    # Act
    name = _profile.selected_profile_name(project_root=project["root"])
    # Assert
    assert name == "magazine"


def test_env_applies_when_no_config_names_a_profile(user, project):
    # Arrange
    set_env("SCITEX_WRITER_ARTICLE_PROFILE", "magazine")  # restored by user_scope
    # Act
    name = _profile.selected_profile_name(project_root=project["root"])
    # Assert
    assert name == "magazine"


def test_bundle_profile_overrides_config(user, project):
    # Arrange
    _write(project["scope"] / "config.yaml", "article_profile: paper\n")
    # Act
    resolved = _profile.resolve_profile(
        bundle={"profile": "magazine"}, project_root=project["root"]
    )
    # Assert
    assert resolved["name"] == "magazine"


def test_argument_overrides_bundle(user, project):
    # Arrange
    bundle = {"profile": "magazine"}
    # Act
    resolved = _profile.resolve_profile(
        "paper", bundle=bundle, project_root=project["root"]
    )
    # Assert
    assert resolved["name"] == "paper"


def test_profile_can_be_a_yaml_path(user, project, tmp_path):
    # Arrange
    path = _write(tmp_path / "mine.yaml", "extends: magazine\naccent_color: '445566'\n")
    # Act
    resolved = _profile.resolve_profile(str(path), project_root=project["root"])
    # Assert
    assert (resolved["accent_color"], resolved["page"]["columns"]) == ("445566", 2)


def test_profile_can_be_inline(user, project):
    # Arrange
    spec = {"extends": "magazine", "citations": {"marks": "bracket"}}
    # Act
    resolved = _profile.resolve_profile(spec, project_root=project["root"])
    # Assert
    assert (resolved["citations"], resolved["page"]["columns"]) == (
        {"marks": "bracket", "list": True},
        2,
    )


def test_builtin_only_ignores_project_and_user_profiles(user, project):
    # Arrange
    _write(project["scope"] / "profiles" / "magazine.yaml", "accent_color: 'FFFFFF'\n")
    # Act
    resolved = _profile.resolve_profile(
        "magazine", project_root=project["root"], builtin_only=True
    )
    # Assert
    assert resolved["accent_color"] == "1F3A5F"


def test_unknown_profile_is_refused(user, project):
    # Arrange
    # Act
    message = _error(
        lambda: _profile.resolve_profile("nope", project_root=project["root"])
    )
    # Assert
    assert "'nope' not found" in message


def test_invalid_profile_value_is_refused(user, project):
    # Arrange
    _write(project["scope"] / "profiles" / "bad.yaml", "page: {columns: 3}\n")
    # Act
    message = _error(
        lambda: _profile.resolve_profile("bad", project_root=project["root"])
    )
    # Assert
    assert "page/columns" in message


def test_font_with_tex_specials_is_refused(user, project):
    # Arrange
    spec = {"fonts": {"serif": "Evil}\\input{x"}}
    # Act
    message = _error(
        lambda: _profile.resolve_profile(spec, project_root=project["root"])
    )
    # Assert
    assert "fonts/serif" in message


def test_extends_loop_is_refused(user, project):
    # Arrange
    _write(project["scope"] / "profiles" / "a.yaml", "extends: b\n")
    _write(project["scope"] / "profiles" / "b.yaml", "extends: a\n")
    # Act
    message = _error(
        lambda: _profile.resolve_profile("a", project_root=project["root"])
    )
    # Assert
    assert "loops" in message


@pytest.fixture()
def outside(tmp_path):
    """A valid profile file OUTSIDE every profiles directory."""
    path = _write(tmp_path / "outside.yaml", "page: {columns: 2}\n")
    return path.with_suffix("")


def _climb_to(target, start) -> str:
    """``target`` as a relative path from ``start`` (``../..`` traversal)."""
    import os

    return os.path.relpath(target, start)


@pytest.mark.parametrize("route", ["web_name", "bundle", "config", "extends"])
def test_profile_name_cannot_traverse_out_of_the_profile_dirs(
    route, user, project, outside
):
    # Arrange
    climb = _climb_to(outside, _profile.BUILTIN_DIR)
    calls = {
        "web_name": lambda: _profile.resolve_profile(climb, builtin_only=True),
        "bundle": lambda: _profile.resolve_profile(
            bundle={"profile": climb}, project_root=project["root"]
        ),
        "config": lambda: _profile.resolve_profile(project_root=project["root"]),
        "extends": lambda: _profile.resolve_profile(
            {"extends": climb}, builtin_only=True
        ),
    }
    _write(project["scope"] / "config.yaml", f"article_profile: '{climb}'\n")
    # Act
    message = _error(calls[route])
    # Assert
    assert message and (
        "invalid layout profile name" in message or "extends" in message
    )


def test_dotted_profile_names_still_resolve(user, project):
    # Arrange
    _write(project["scope"] / "profiles" / "monthly.v2.yaml", "extends: magazine\n")
    # Act
    resolved = _profile.resolve_profile("monthly.v2", project_root=project["root"])
    # Assert
    assert resolved["page"]["columns"] == 2


def test_listing_shows_each_name_once_from_the_winning_scope(user, project):
    # Arrange
    _write(project["scope"] / "profiles" / "magazine.yaml", "description: ours\n")
    # Act
    listed = {p["name"]: p["scope"] for p in _profile.list_profiles(project["root"])}
    # Assert
    assert listed == {"magazine": "project", "paper": "package"}


# EOF
