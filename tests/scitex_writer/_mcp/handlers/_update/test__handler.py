"""Smoke test: `scitex_writer._mcp.handlers._update._handler` imports cleanly."""

import importlib
from pathlib import Path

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


def _copy_from_engine(root, rel):
    from scitex_writer.workspace_layout import engine_root

    dst = root / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes((engine_root() / rel).read_bytes())
    return dst


def _legacy_project(root):
    """A project as a pre-2.49 release left it: content plus a vendored engine
    whose files are byte-identical to the installed engine's."""
    (root / "00_shared").mkdir()
    (root / "00_shared" / "title.tex").write_text("\\title{Mine}\n")
    _copy_from_engine(root, "compile.sh")
    _copy_from_engine(root, "scripts/shell/modules/cleanup.sh")
    return root


def _git(project, *args):
    import subprocess

    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    git += ["-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false"]
    subprocess.run(git + list(args), cwd=project, check=True, capture_output=True)


def _committed(project):
    _git(project, "init", "-q")
    _git(project, "add", "-A")
    _git(project, "commit", "-qm", "workspace")
    return project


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
    project = _committed(_v245_project(tmp_path))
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
    project = _committed(_v245_project(tmp_path))
    (project / "00_shared" / "title.tex").write_text("\\title{Edited}\n")
    # Act: no force -- the template sync is refused for the local edit.
    update_project(str(project), dry_run=False, allow_outdated=True)
    # Assert
    assert ((project / "compile.sh").exists(), (project / "scripts").exists()) == (
        False,
        False,
    )


def test_update_keeps_an_author_file_under_scripts_python_without_git(tmp_path):
    """Review of #605: in a workspace without git nothing is recoverable, so a
    file that is not a byte-identical engine copy must survive."""
    # Arrange
    project = _legacy_project(tmp_path)
    helper = project / "scripts" / "python" / "my_helper.py"
    helper.parent.mkdir(parents=True)
    helper.write_text("print('mine')\n")
    # Act
    result = update_project(
        str(project), dry_run=False, force=True, allow_outdated=True
    )
    # Assert
    assert (
        helper.read_text(),
        result["engine_kept"],
        "scripts/python/my_helper.py" in result.get("message", result.get("error")),
        (project / "compile.sh").exists(),
    ) == ("print('mine')\n", ["scripts/python/my_helper.py"], True, False)


def test_update_keeps_uncommitted_author_files_under_scripts_python(tmp_path):
    """Review of #605: an untracked helper and an edited tracked engine copy
    under scripts/python must both survive the pre-safety-check prune."""
    # Arrange
    project = _committed(_v245_project(tmp_path))
    untracked = project / "scripts" / "python" / "my_helper.py"
    untracked.write_text("print('mine')\n")
    edited = project / "scripts" / "python" / "merge_bibliographies.py"
    edited.write_text(edited.read_text() + "# my local fix\n")
    # Act: no force -- the run is refused for the uncommitted changes.
    result = update_project(str(project), dry_run=False, allow_outdated=True)
    # Assert
    assert (
        result["success"],
        untracked.read_text(),
        edited.read_text().endswith("# my local fix\n"),
        sorted(result["engine_kept"]),
        (project / "compile.sh").exists(),
    ) == (
        False,
        "print('mine')\n",
        True,
        ["scripts/python/merge_bibliographies.py", "scripts/python/my_helper.py"],
        False,
    )


def test_update_keeps_a_modified_tracked_copy_even_with_force(tmp_path):
    # Arrange
    project = _committed(_v245_project(tmp_path))
    edited = project / "scripts" / "python" / "merge_bibliographies.py"
    edited.write_text("# my local fix\n")
    # Act
    result = update_project(
        str(project), dry_run=False, force=True, allow_outdated=True
    )
    # Assert
    assert (edited.read_text(), result["engine_kept"]) == (
        "# my local fix\n",
        ["scripts/python/merge_bibliographies.py"],
    )


def test_after_update_the_engine_merge_runs_with_the_installed_bibtexparser(
    tmp_path,
):
    # Arrange
    import subprocess
    import sys

    from scitex_writer.workspace_layout import engine_root

    project = _committed(_v245_project(tmp_path))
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


def test_a_clean_project_is_not_refused_because_of_the_removal(tmp_path):
    # Arrange
    project = _committed(_legacy_project(tmp_path))
    # Act
    result = update_project(str(project), dry_run=False, allow_outdated=True)
    # Assert
    assert result["success"], result["error"]


def test_the_update_brings_the_packages_file_of_the_template(tmp_path):
    # Arrange
    project = _legacy_project(tmp_path)
    style = _copy_from_engine(project, "00_shared/latex_styles/packages.tex")
    style.write_text("\\sisetup{round-mode=figures,round-precision=3}\n")
    (project / "01_manuscript/contents").mkdir(parents=True)
    link = project / "01_manuscript/contents/latex_styles"
    link.symlink_to("../../00_shared/latex_styles")
    _committed(project)
    # Act
    result = update_project(str(project), dry_run=False, allow_outdated=True)
    # Assert
    template = Path(result["source"]) / "00_shared/latex_styles/packages.tex"
    assert style.read_bytes() == template.read_bytes()
