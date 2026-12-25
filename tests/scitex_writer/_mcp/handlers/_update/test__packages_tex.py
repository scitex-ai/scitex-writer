#!/usr/bin/env python3
# File: tests/scitex_writer/_mcp/handlers/_update/test__packages_tex.py

r"""update-project ends the rounding in both ``packages.tex`` of a project.

Only the template's own line is replaced; what the author changed stays.
"""

import hashlib
import shutil
from pathlib import Path

import pytest

from scitex_writer._mcp.handlers._update import update_project

_REPO = Path(__file__).resolve().parents[5]
_FIRST = "00_shared/latex_styles/packages.tex"
_SECOND = "03_revision/contents/latex_styles/packages.tex"
_OLD = "\\sisetup{round-mode=figures,round-precision=3}"
_NEW = "\\sisetup{round-mode=none}"


def _shipped() -> frozenset:
    from scitex_writer._mcp.handlers._update._packages_tex import SHIPPED

    return SHIPPED


def _text(line: str = _OLD, more: str = "") -> str:
    """A ``packages.tex`` the author worked on, with ``line`` for the numbers."""
    return f"\\usepackage{{siunitx}}\n%% mine\n{line}\n{more}\\usepackage{{mypack}}\n"


def _project(folder: Path, first: str, second=None) -> Path:
    """A project with these two files; ``second``: a text, a link or nothing."""
    for part in ("00_shared", "01_manuscript"):
        shutil.copytree(_REPO / part, folder / part, symlinks=True)
    (folder / _FIRST).write_text(first, encoding="utf-8", newline="")
    if second is not None:
        shutil.copytree(_REPO / "03_revision", folder / "03_revision", symlinks=True)
        if second != "link":
            # Hub projects hold copies there; the template has links.
            styles = (folder / _SECOND).parent
            for link in [path for path in styles.iterdir() if path.is_symlink()]:
                text = link.read_bytes()
                link.unlink()
                link.write_bytes(text)
            (folder / _SECOND).write_text(second, encoding="utf-8")
    return folder


def _update(project: Path, dry_run: bool = False) -> dict:
    result = update_project(str(project), dry_run=dry_run, allow_outdated=True)
    assert result["success"], result.get("error")
    return result


def _held(project: Path, name: str) -> str:
    return (project / name).read_bytes().decode("utf-8")


def test_the_line_is_replaced_in_both_files_and_nothing_else(tmp_path):
    # Arrange
    project = _project(tmp_path, _text(), _text(more="% second\n"))
    # Act
    result = _update(project)
    # Assert
    held = _held(project, _FIRST), _held(project, _SECOND)
    said = [name for name in (_FIRST, _SECOND)
            if any(line.startswith(f"{name}: {_OLD} is now {_NEW}")
                   for line in result["packages_tex"])]  # fmt: skip
    assert (held, said) == (
        (_text(_NEW), _text(_NEW, "% second\n")), [_FIRST, _SECOND],
    )  # fmt: skip


def test_a_line_the_author_changed_stays(tmp_path):
    # Arrange
    line = "\\sisetup{round-mode=figures,round-precision=4}"
    project = _project(tmp_path, _text(line), _text())
    # Act
    _update(project)
    # Assert
    held = _held(project, _FIRST), _held(project, _SECOND)
    assert held == (_text(line), _text(_NEW))


def test_another_setting_of_the_author_stays_beside_the_new_line(tmp_path):
    # Arrange
    more = "\\sisetup{per-mode=symbol}\n"
    project = _project(tmp_path, _text(more=more))
    # Act
    _update(project)
    # Assert
    assert _held(project, _FIRST) == _text(_NEW, more)


def test_the_line_stays_when_a_setting_of_the_author_needs_it(tmp_path):
    # Arrange
    more = "\\sisetup{round-precision=2}\n"
    project = _project(tmp_path, _text(more=more))
    # Act
    said = "\n".join(_update(project)["packages_tex"])
    # Assert
    assert (_held(project, _FIRST), f"{_FIRST}:4" in said) == (_text(more=more), True)


def test_a_single_number_that_loses_its_rounding_is_named(tmp_path):
    # Arrange
    project = _project(tmp_path, _text())
    results = project / "01_manuscript/contents/results.tex"
    results.write_text("\n\\num[round-precision=2]{12345}\n", encoding="utf-8")
    # Act
    said = "\n".join(_update(project)["packages_tex"])
    # Assert
    assert "results.tex:2: \\num[round-precision=2] is not rounded any more" in said


def test_a_project_without_a_revision_is_repaired(tmp_path):
    # Arrange
    project = _project(tmp_path, _text())
    # Act
    _update(project)
    # Assert
    held = _held(project, _FIRST), (project / _SECOND).exists()
    assert held == (_text(_NEW), False)


def test_a_second_file_that_is_a_link_stays_a_link(tmp_path):
    # Arrange
    project = _project(tmp_path, _text(), "link")
    # Act
    result = _update(project)
    # Assert
    told = sum("is now" in line for line in result["packages_tex"])
    assert (
        (project / _SECOND).is_symlink(), _held(project, _SECOND), told,
    ) == (True, _text(_NEW), 1)  # fmt: skip


def test_the_preview_says_it_and_changes_nothing(tmp_path):
    # Arrange
    project = _project(tmp_path, _text())
    # Act
    result = _update(project, dry_run=True)
    # Assert
    said = any("would become" in line for line in result["packages_tex"])
    assert (said, _held(project, _FIRST)) == (True, _text())


def test_line_ends_and_a_copy_of_the_old_file_are_kept(tmp_path):
    # Arrange
    windows = _text().replace("\n", "\r\n")
    project = _project(tmp_path, windows)
    # Act
    result = _update(project)
    # Assert
    copy = (Path(result["backup_dir"]) / _FIRST).read_bytes().decode()
    assert (_held(project, _FIRST), copy) == (
        _text(_NEW).replace("\n", "\r\n"), windows,
    )  # fmt: skip


@pytest.fixture
def before() -> str:
    """The ``packages.tex`` of 2.61, which differs in these lines only."""
    now = (_REPO / _FIRST).read_text(encoding="utf-8")
    start = now.index("%% Numbers in \\num")
    end = now.index(_NEW, start) + len(_NEW)
    before = f"{now[:start]}{_OLD}{now[end:]}"
    if hashlib.sha256(before.encode()).hexdigest() not in _shipped():
        pytest.skip("the template has changed since 2.62; see SHIPPED")
    return before


def test_the_file_of_an_older_template_becomes_the_present_one(tmp_path, before):
    # Arrange
    project = _project(tmp_path, before, before)
    # Act
    result = _update(project)
    # Assert
    template = (Path(result["source"]) / _FIRST).read_text(encoding="utf-8")
    assert [_held(project, name) for name in (_FIRST, _SECOND)] == [template] * 2


def test_the_file_of_this_template_is_known_as_shipped():
    # Arrange
    present = (_REPO / _FIRST).read_bytes()
    # Act
    known = hashlib.sha256(present).hexdigest() in _shipped()
    # Assert: add the hash whenever the file changes, or later updates keep it
    assert known


# EOF
