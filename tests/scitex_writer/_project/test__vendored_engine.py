"""Telling a pristine engine copy from anything else (review of #605).

``vendored_engine_paths`` lists by location; ``is_pristine_engine_copy`` is
what lets a caller delete only what is provably the engine's.
"""

from pathlib import Path

from scitex_writer.workspace_layout import (
    engine_root,
    is_pristine_engine_copy,
    prune_vendored_engine,
)


def _copy(ws: Path, rel: str) -> Path:
    dst = ws / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes((engine_root() / rel).read_bytes())
    return dst


def test_a_byte_identical_engine_file_is_pristine(tmp_path: Path):
    # Arrange
    copy = _copy(tmp_path, "scripts/python/merge_bibliographies.py")
    # Act
    pristine = is_pristine_engine_copy(tmp_path, copy)
    # Assert
    assert pristine is True


def test_an_edited_engine_file_is_not_pristine(tmp_path: Path):
    # Arrange
    copy = _copy(tmp_path, "scripts/python/merge_bibliographies.py")
    copy.write_text(copy.read_text() + "# local fix\n")
    # Act
    pristine = is_pristine_engine_copy(tmp_path, copy)
    # Assert
    assert pristine is False


def test_an_author_file_the_engine_does_not_ship_is_not_pristine(tmp_path: Path):
    # Arrange
    helper = tmp_path / "scripts" / "python" / "my_helper.py"
    helper.parent.mkdir(parents=True)
    helper.write_text("print('mine')\n")
    # Act
    pristine = is_pristine_engine_copy(tmp_path, helper)
    # Assert
    assert pristine is False


def test_a_symlink_to_the_engine_file_is_not_pristine(tmp_path: Path):
    # Arrange
    link = tmp_path / "scripts" / "python" / "merge_bibliographies.py"
    link.parent.mkdir(parents=True)
    link.symlink_to(engine_root() / "scripts" / "python" / "merge_bibliographies.py")
    # Act
    pristine = is_pristine_engine_copy(tmp_path, link)
    # Assert
    assert pristine is False


def test_prune_only_removes_the_paths_it_is_given(tmp_path: Path):
    # Arrange
    (tmp_path / "00_shared").mkdir()
    engine_copy = _copy(tmp_path, "scripts/shell/modules/cleanup.sh")
    helper = tmp_path / "scripts" / "python" / "my_helper.py"
    helper.parent.mkdir(parents=True)
    helper.write_text("print('mine')\n")
    # Act
    removed = prune_vendored_engine(tmp_path, only=[engine_copy])
    # Assert
    assert (removed, engine_copy.exists(), helper.is_file()) == (
        [engine_copy],
        False,
        True,
    )
