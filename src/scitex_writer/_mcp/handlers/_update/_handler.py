#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_update/_handler.py

"""Main update handler: orchestrates file sync with safety checks."""

import shutil
from pathlib import Path
from typing import Optional

from ....workspace_layout import (
    is_pristine_engine_copy,
    prune_vendored_engine,
    vendored_engine_paths,
    workspace_dir,
)
from ...utils import resolve_project_path
from ._constants import PRESERVED_PATHS
from ._diff import backup_files, collect_sync_files, compare_files
from ._fossil import neutralise_fossil_changelog
from ._git_safety import (
    committed_unmodified,
    git_status_summary,
    has_uncommitted_changes,
    is_git_repo,
)
from ._packages_tex import PackagesTex
from ._pristine import refresh_pristine_contents
from ._source import find_package_root, read_version
from ._source_check import outdated_source_error, source_report


def _restamp_version_tex(project_path: Path, pkg_version: str) -> None:
    """Re-stamp 00_shared/scitex_writer_version.tex to the vendored version.

    The compile (_compile.py) rewrites this for PDF metadata, but only AT compile
    time -- so after a re-vendor the visible "Compiled by SciTeX Writer vX"
    colophon + PDF Creator would still show the OLD version until the next
    compile. Re-stamp it here so it is correct immediately. Best-effort.

    RENDERED BY :func:`version_stamp_tex`, the same function the compile path
    uses. The version here answers a DIFFERENT question from the compile's --
    "what was vendored into this workspace" rather than "what is running" -- so
    the value legitimately differs after a tag/branch update, but the FORMAT must
    not: this used to write both macros itself, which is how one PDF came to
    carry two claims that could drift apart (2026-08-18 card).
    """
    from ...._utils._workspace_files import UNREADABLE
    from .._version_truth import write_version_stamp

    try:
        if not (project_path / "00_shared").exists():
            return
        write_version_stamp(project_path, pkg_version)
    except UNREADABLE:
        pass


def update_project(
    project_dir: str,
    branch: Optional[str] = None,
    tag: Optional[str] = None,
    dry_run: bool = True,
    force: bool = False,
    allow_outdated: bool = False,
) -> dict:
    """Update the template files of an existing scitex-writer project.

    Syncs template files (base.tex, styles, Makefile) from the installed
    scitex-writer package to the project, and REMOVES the compile-engine copies
    a project created before 2.49 carries (compile.sh, scripts/,
    config/load_config.sh): the engine runs from the installed package, so
    ``pip install -U scitex-writer`` alone upgrades it. User content is never
    modified.

    THE VENDOR SOURCE IS THE INSTALLED PACKAGE. Running this on an outdated
    scitex-writer vendors an outdated engine and reports success — the project
    then carries bugs the fleet has already fixed, with nothing to say so. When
    we can prove the source is stale we refuse and hand back the upgrade command;
    when PyPI is unreachable we proceed but say the check did not happen. Silence
    must never read as "you are current".

    Parameters
    ----------
    project_dir : str
        Path to the existing scitex-writer project.
    branch : str, optional
        Update from a specific template branch (triggers GitHub clone).
    tag : str, optional
        Update from a specific template tag (triggers GitHub clone).
    dry_run : bool
        If True, report what would change without touching any files.
    force : bool
        If True, skip the uncommitted-changes git safety check.
    allow_outdated : bool
        If True, vendor from an outdated installed package anyway. Off by
        default: a stale vendor is the bug, not an inconvenience.

    Returns
    -------
    dict
        success, source, modified, added, unchanged, backup_dir, dry_run,
        git_safe, warnings, message, source_version, latest_version,
        is_outdated, source_note, error (on failure)
    """
    try:
        project_path = resolve_project_path(project_dir)

        if not project_path.exists():
            return {"success": False, "error": f"Project not found: {project_path}"}

        # Run from the PROJECT ROOT (where create-project was pointed), the
        # template files live in its workspace, <project>/.scitex/writer.
        if not (project_path / "00_shared").exists():
            candidate = workspace_dir(project_path)
            if (candidate / "00_shared").is_dir():
                project_path = candidate

        if not (project_path / "00_shared").exists():
            return {
                "success": False,
                "error": (
                    f"{project_path} does not look like a scitex-writer project "
                    "(00_shared/ directory not found)."
                ),
            }

        # MIGRATION (2.49): the engine runs from the installed package, so the
        # copies an older release vendored in (compile.sh, scripts/,
        # config/load_config.sh, the vendor stamp) are dead weight that only
        # misleads a reader about which engine runs.
        #
        # This runs BEFORE the git-safety and outdated-source refusals below,
        # because behind them a workspace with unrelated local edits, or whose
        # writer was merely behind PyPI, kept its 2.45-era scripts/ and
        # `./compile.sh` went on running the old bibliography merge (dog-food
        # 2026-12-06). Running first is only safe because it deletes nothing
        # that cannot be recovered: see _split_engine_copies.
        #
        # The changes of the AUTHOR are looked for first: the removal is a change
        # too, and a clean project was refused because of it.
        warnings: list[str] = []
        safety_error = _check_git_safety(
            project_path, project_dir, dry_run, force, warnings
        )
        engine_removed, engine_kept = _split_engine_copies(project_path)
        if not dry_run and engine_removed:
            prune_vendored_engine(
                project_path, only=[project_path / rel for rel in engine_removed]
            )

        git_safe = True
        if safety_error:
            safety_error["engine_removed"] = engine_removed
            safety_error["engine_kept"] = engine_kept
            safety_error["error"] = safety_error.get("error", "") + (
                _engine_removed_message(engine_removed, engine_kept, dry_run)
            )
            return safety_error
        if warnings:
            git_safe = False

        # Resolve source template
        source_dir, is_temp = find_package_root(branch, tag)
        pkg_version = read_version(source_dir)

        # Only the INSTALLED package can be silently stale. An explicit
        # branch/tag is a deliberate choice, so we do not second-guess it.
        source_info = {}
        if not (branch or tag):
            source_info = source_report(pkg_version)
            if source_info.get("is_outdated") and not allow_outdated:
                if is_temp:
                    shutil.rmtree(str(source_dir.parent), ignore_errors=True)
                return {
                    "success": False,
                    "error": outdated_source_error(
                        pkg_version, source_info["latest_version"]
                    )
                    + _engine_removed_message(engine_removed, engine_kept, dry_run),
                    "engine_removed": engine_removed,
                    "engine_kept": engine_kept,
                    **source_info,
                }

        try:
            source_files = collect_sync_files(source_dir, project_path)
            modified, added, unchanged = compare_files(source_files, project_path)
            packages = PackagesTex(project_path, source_dir)
            modified = [rel for rel in modified if packages.whole(project_path, rel)]

            backup_dir = None
            if not dry_run and (modified or added):
                backup_dir = _apply_updates(project_path, source_files, modified, added)
            if not dry_run:
                where = backup_dir or _new_backup_dir(project_path)
                backup_dir = where if packages.replace_line(where) else backup_dir

            # Template text in contents/ the author never edited (byte-identical
            # to an earlier shipped default) gets the current default.
            content_backup = backup_dir or _new_backup_dir(project_path)
            content_refreshed = refresh_pristine_contents(
                source_dir, project_path, content_backup, dry_run
            )
            if content_refreshed and not dry_run:
                backup_dir = content_backup
        finally:
            if is_temp:
                shutil.rmtree(str(source_dir.parent), ignore_errors=True)

        # The scaffolded engine CHANGELOG.md is in no sync list, so it freezes at
        # the version the project was created on and then keeps NAMING it -- a
        # second, lying answer to "what engine is this?" (a tree stamped 2.24.7
        # carried a changelog saying 2.9.0, and it was believed). Replace it with
        # a pointer to the real one; reported, never silent.
        fossil_neutralised = neutralise_fossil_changelog(
            project_path, pkg_version, dry_run=dry_run
        )

        if not dry_run:
            # Refresh the visible colophon / PDF-Creator stamp so it shows
            # the vendored version immediately (without waiting for a recompile).
            _restamp_version_tex(project_path, pkg_version)

        return {
            "success": True,
            "dry_run": dry_run,
            "fossil_changelog_neutralised": fossil_neutralised,
            "engine_removed": engine_removed,
            "engine_kept": engine_kept,
            "git_safe": git_safe,
            "warnings": warnings,
            "source": str(source_dir),
            "version": pkg_version,
            "modified": modified,
            "added": added,
            "unchanged": unchanged,
            "content_refreshed": content_refreshed,
            "packages_tex": packages.messages(dry_run),
            "backup_dir": str(backup_dir) if backup_dir else None,
            # Legacy compatibility keys
            "updated_paths": modified + added,
            "skipped_paths": [],
            "missing_paths": [],
            "preserved_paths": [str(p) for p in PRESERVED_PATHS],
            # Which scitex-writer this tree was vendored FROM, and whether that
            # was the current one. Reported even on success: a caller must be
            # able to see the source without inferring it.
            **source_info,
            "message": _build_message(
                project_path,
                modified,
                added,
                unchanged,
                dry_run,
                backup_dir,
                refreshed=len(content_refreshed),
            )
            + "".join(f"\n{line}" for line in packages.messages(dry_run))
            + _content_refreshed_message(content_refreshed, dry_run)
            + _engine_removed_message(engine_removed, engine_kept, dry_run),
        }

    except Exception as e:
        return {"success": False, "error": str(e)}


def _check_git_safety(
    project_path: Path,
    project_dir: str,
    dry_run: bool,
    force: bool,
    warnings: list[str],
) -> Optional[dict]:
    """Check git safety. Returns error dict or None if safe."""
    if is_git_repo(project_path):
        if not dry_run and not force and has_uncommitted_changes(project_path):
            status = git_status_summary(project_path)
            return {
                "success": False,
                "git_safe": False,
                "error": (
                    "Uncommitted changes detected in the project. "
                    "Commit or stash them first so you can revert if needed.\n\n"
                    f"  git -C {project_path} stash\n"
                    f"  scitex-writer update {project_dir}\n"
                    f"  git -C {project_path} stash pop\n\n"
                    f"Or pass --force / force=True to skip this check.\n\n"
                    f"Git status:\n{status}"
                ),
            }
    else:
        warnings.append(
            "Project is not a git repository. "
            "Cannot revert engine changes via git if something goes wrong."
        )
    return None


def _apply_updates(
    project_path: Path,
    source_files: dict[str, Path],
    modified: list[str],
    added: list[str],
) -> Optional[Path]:
    """Apply file updates with backup. Returns backup_dir or None."""
    backup_dir = None
    if modified:
        backup_dir = backup_files(project_path, modified)

    for rel in modified + added:
        src = source_files[rel]
        dst = project_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            # A previous vendor may have set this engine file read-only
            # (see _set_engine_readonly). Restore the write bit before
            # overwriting so a re-vendor never fails on the second run --
            # this is what keeps update-project idempotent.
            dst.chmod(dst.stat().st_mode | 0o200)
        shutil.copy2(src, dst)

    # Ensure compile.sh is executable
    compile_sh = project_path / "compile.sh"
    if compile_sh.exists():
        compile_sh.chmod(compile_sh.stat().st_mode | 0o111)

    # Ensure scripts are executable
    scripts_dir = project_path / "scripts"
    if scripts_dir.is_dir():
        for script in scripts_dir.rglob("*.sh"):
            script.chmod(script.stat().st_mode | 0o111)

    # Make the freshly-vendored engine files read-only in the consumer
    # workspace so an accidental local edit fails loudly instead of being
    # silently lost on the next re-vendor. Done LAST so it sees the final
    # (post +x) mode bits. PRESERVED_PATHS (consumer-owned) files are never
    # in the sync set, so they are untouched and stay writable.
    _set_engine_readonly(project_path, modified + added)

    return backup_dir


def _set_engine_readonly(project_path: Path, written_rels: list[str]) -> None:
    """Set freshly-vendored engine files read-only in the CONSUMER workspace.

    Engine-vendored files are overwritten by every re-vendor, so a local edit
    is always lost -- worse, it silently masks the need to fix the file
    upstream in scitex-writer (the band-aid class of bug this guards against).
    Marking them read-only (r-x for executables, r-- otherwise) turns an
    accidental edit into an immediate, visible permission error, forcing the
    fix upstream. update-project clears the write bit again before re-writing
    (see _apply_updates), so this stays idempotent across repeated runs. Git
    only tracks the +x bit, so these perms live only in the consumer
    workspace, never in a commit. Best-effort: a chmod failure never aborts a
    vendor.
    """
    for rel in written_rels:
        dst = project_path / rel
        if not dst.is_file():
            continue
        try:
            executable = bool(dst.stat().st_mode & 0o111)
            dst.chmod(0o555 if executable else 0o444)
        except OSError:
            pass


def _split_engine_copies(project_path: Path) -> tuple[list[str], list[str]]:
    """Split the workspace's old engine paths into (removable, kept).

    :func:`vendored_engine_paths` lists by LOCATION -- everything under
    ``scripts/shell`` and ``scripts/python`` among it -- so it also matches an
    author's own helper or edited copy placed there. A path is removable only
    when deleting it provably loses nothing:

    * its bytes equal the installed engine's file (or it is writer's own
      stamp/marker), so it is an engine copy whatever the workspace is; or
    * in a git workspace, git tracks it and it is unmodified against
      ``HEAD``, so ``git checkout`` restores it exactly.

    Everything else -- untracked or modified files in a git workspace, and any
    non-matching file in a workspace without git -- is kept and reported.
    """
    candidates = vendored_engine_paths(project_path)
    recoverable = (
        committed_unmodified(project_path, candidates)
        if candidates and is_git_repo(project_path)
        else set()
    )
    removable: list[str] = []
    kept: list[str] = []
    for path in candidates:
        rel = path.relative_to(project_path).as_posix()
        if path in recoverable or is_pristine_engine_copy(project_path, path):
            removable.append(rel)
        else:
            kept.append(rel)
    return removable, kept


def _engine_removed_message(
    engine_removed: list[str], engine_kept: list[str], dry_run: bool
) -> str:
    """Lines on the vendored engine copies, or nothing when there were none."""
    parts = []
    if engine_removed:
        verb = "Would remove" if dry_run else "Removed"
        parts.append(
            f"\n{verb} {len(engine_removed)} vendored engine file(s) (compile.sh, "
            "scripts/ ...): compiles run the installed scitex-writer package. "
            "Compile with `scitex-writer compile-manuscript -p <project>` (not "
            "./compile.sh)."
        )
    if engine_kept:
        shown = "\n".join(f"  {rel}" for rel in engine_kept[:10])
        more = (
            f"\n  ... and {len(engine_kept) - 10} more" if len(engine_kept) > 10 else ""
        )
        parts.append(
            f"\nKept {len(engine_kept)} file(s) at old engine paths: they differ "
            "from the installed engine and git cannot restore them (untracked, "
            "modified, or no git repository). Compiles ignore them. Delete any "
            f"that are stale engine copies yourself:\n{shown}{more}"
        )
    return "".join(parts)


def _new_backup_dir(project_path: Path) -> Path:
    """The timestamped backup directory backup_files() would use."""
    from datetime import datetime

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return project_path / ".update_backup" / timestamp


def _content_refreshed_message(refreshed: list[str], dry_run: bool) -> str:
    """Name the unedited template content files given the current default."""
    if not refreshed:
        return ""
    verb = "Would refresh" if dry_run else "Refreshed"
    return (
        f"\n{verb} {len(refreshed)} unedited template file(s) in contents/ "
        "(identical to an earlier default): " + ", ".join(refreshed)
    )


def _build_message(
    project_path: Path,
    modified: list[str],
    added: list[str],
    unchanged: list[str],
    dry_run: bool,
    backup_dir: Optional[Path],
    refreshed: int = 0,
) -> str:
    """Build a human-readable summary message."""
    parts = []

    if dry_run:
        parts.append("Dry run -- no files modified.")
    else:
        total = len(modified) + len(added)
        if total or refreshed:
            parts.append(f"Updated {total + refreshed} file(s) in {project_path}.")
            if backup_dir:
                parts.append(f"Backup: {backup_dir}")
            parts.append(f"Review changes: git -C {project_path} diff")
        else:
            parts.append("Already up to date.")

    parts.append(
        f"{len(modified)} modified, {len(added)} new, {len(unchanged)} unchanged"
    )

    return "\n".join(parts)


# EOF
