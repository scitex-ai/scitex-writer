"""Smoke test: `scitex_writer._mcp.handlers._update._handler` imports cleanly."""

import importlib

from scitex_writer._mcp.handlers._update._handler import (
    _restamp_version_tex,
    update_project,
)


def test_module_exposes_collect_sync_files():
    # Arrange
    # Act
    module = importlib.import_module("scitex_writer._mcp.handlers._update._handler")
    # Assert
    assert hasattr(module, "collect_sync_files")


def _legacy_project(root):
    """A project as a pre-2.49 release left it: content plus a vendored engine."""
    (root / "00_shared").mkdir()
    (root / "00_shared" / "title.tex").write_text("\\title{Mine}\n")
    (root / "compile.sh").write_text("#!/bin/bash\n")
    module = root / "scripts" / "shell" / "modules" / "cleanup.sh"
    module.parent.mkdir(parents=True)
    module.write_text("#!/bin/bash\n")
    return root


def test_update_project_removes_the_vendored_engine(tmp_path):
    # Arrange
    project = _legacy_project(tmp_path)
    # Act
    result = update_project(
        str(project), dry_run=False, force=True, allow_outdated=True
    )
    # Assert
    assert (
        result["success"],
        sorted(result["engine_removed"]),
        (project / "compile.sh").exists(),
        (project / "scripts").exists(),
    ) == (True, ["compile.sh", "scripts/shell/modules/cleanup.sh"], False, False)


def test_update_project_preview_lists_but_keeps_the_vendored_engine(tmp_path):
    # Arrange
    project = _legacy_project(tmp_path)
    # Act
    result = update_project(str(project), dry_run=True, allow_outdated=True)
    # Assert
    assert result["engine_removed"] and (project / "compile.sh").is_file()


def _v245_project(root):
    """A 2.45-era workspace: its vendored merge script still imports the
    bibtexparser 1.x modules (gone in 2.x) -- what the dog-food project held."""
    _legacy_project(root)
    old_merge = root / "scripts" / "python" / "merge_bibliographies.py"
    old_merge.parent.mkdir(parents=True)
    old_merge.write_text(
        "from bibtexparser.bibdatabase import BibDatabase\n"
        "print('ERROR: bibtexparser not installed')\n"
    )
    bib = root / "00_shared" / "bib_files" / "bibliography.bib"
    bib.parent.mkdir(parents=True)
    bib.write_text(
        "@misc{Tool2024,\n  title = {A research software package},\n"
        "  year = {2024}\n}\n"
    )
    return root


def test_update_removes_the_vendored_engine_even_when_the_install_is_behind(
    tmp_path,
):
    """Dog-food 2026-12-06: the outdated-source refusal came FIRST, so a writer
    merely behind PyPI left the 2.45 scripts/ in place and `./compile.sh` kept
    running the broken merge. Removing stale engine copies needs no template."""
    # Arrange: no allow_outdated -- refused or not, the engine copies must go.
    project = _v245_project(tmp_path)
    # Act
    result = update_project(str(project), dry_run=False, force=True)
    # Assert
    assert (
        (project / "compile.sh").exists(),
        (project / "scripts" / "python" / "merge_bibliographies.py").exists(),
        "scripts/python/merge_bibliographies.py" in result["engine_removed"],
    ) == (False, False, True)


def test_update_removes_the_vendored_engine_in_a_repo_with_local_edits(tmp_path):
    """Second dog-food rerun: the workspace had uncommitted author edits, the
    git-safety refusal returned first, and compile.sh stayed."""
    # Arrange
    import subprocess

    project = _v245_project(tmp_path)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    git += ["-c", "core.hooksPath=/dev/null"]
    subprocess.run(git + ["init", "-q"], cwd=project, check=True)
    subprocess.run(git + ["add", "-A"], cwd=project, check=True)
    subprocess.run(git + ["commit", "-qm", "v2.45 workspace"], cwd=project, check=True)
    (project / "00_shared" / "title.tex").write_text("\\title{Edited}\n")
    # Act: no force -- the template sync is refused for the local edit.
    update_project(str(project), dry_run=False, allow_outdated=True)
    # Assert
    assert ((project / "compile.sh").exists(), (project / "scripts").exists()) == (
        False,
        False,
    )


def test_after_update_the_engine_merge_runs_with_the_installed_bibtexparser(
    tmp_path,
):
    # Arrange
    import subprocess
    import sys

    from scitex_writer.workspace_layout import engine_root

    project = _v245_project(tmp_path)
    update_project(str(project), dry_run=False, force=True)
    merge = engine_root() / "scripts" / "python" / "merge_bibliographies.py"
    # Act
    proc = subprocess.run(
        [
            sys.executable,
            str(merge),
            str(project / "00_shared" / "bib_files"),
            "--include-output",
            "--force",
            "-q",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    # Assert
    assert (
        proc.returncode,
        "@misc{Tool2024"
        in (project / "00_shared" / "bib_files" / "bibliography.bib").read_text(),
    ) == (0, True), proc.stdout + proc.stderr


def test_restamp_version_tex_sets_colophon_version(tmp_path):
    # Arrange
    (tmp_path / "00_shared").mkdir()
    # Act
    _restamp_version_tex(tmp_path, "2.24.0")
    # Assert
    text = (tmp_path / "00_shared" / "scitex_writer_version.tex").read_text()
    assert "\\def\\ScitexWriterVersion{2.24.0}" in text


def test_restamp_version_tex_noop_without_00shared(tmp_path):
    # Arrange
    target = tmp_path / "00_shared" / "scitex_writer_version.tex"
    # Act
    _restamp_version_tex(tmp_path, "2.24.0")
    # Assert
    assert not target.exists()
