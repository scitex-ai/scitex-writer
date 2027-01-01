#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_export.py

"""Export handlers: arXiv manuscript packaging."""

import subprocess

from ..utils import resolve_project_path


def _not_approved(paper) -> dict | None:
    """The refusal, when somebody must still approve this version of the paper."""
    from ..._utils._approvals import Approvals, Broken, Unreadable
    from ..._utils._workspace_files import WorkspaceFiles

    try:
        waits_for = Approvals(WorkspaceFiles(paper)).waits_for()
    except (Broken, Unreadable, OSError) as exc:
        error = f"Nobody can tell who approved this paper: {exc}"
        return {"success": False, "code": "approvals_unknown", "error": error}
    if not waits_for:
        return None
    error = "This version still waits for the approval of " + ", ".join(waits_for)
    return {
        "success": False,
        "code": "not_approved",
        "waits_for": waits_for,
        "error": error,
    }


def export_manuscript(
    project_dir: str,
    output_dir: str | None = None,
    format: str = "arxiv",
) -> dict:
    """Export manuscript as arXiv-ready tarball."""
    from ..._compile._slot_words import not_in_a_place
    from ..._compile._turned_off import (
        compile_places,
        compiling_is_off,
        says_turned_off,
        turned_off_answer,
    )
    from ...workspace_layout import EngineNotFoundError, engine_env, engine_root

    if compiling_is_off():
        return turned_off_answer()
    if compile_places():
        return not_in_a_place("the package for arXiv")
    project_path = resolve_project_path(project_dir)
    refused = _not_approved(project_path)
    if refused:
        return refused
    try:
        export_script = engine_root() / "scripts" / "shell" / "export_arxiv.sh"
    except EngineNotFoundError as exc:
        return {"success": False, "error": str(exc)}

    if not export_script.exists():
        return {
            "success": False,
            "error": f"export_arxiv.sh not found in the writer engine at {export_script}",
        }

    cmd = ["env", "-u", "BASH_ENV", "/bin/bash", str(export_script)]

    if output_dir:
        cmd.extend(["--output-dir", output_dir])

    try:
        result = subprocess.run(
            cmd,
            cwd=str(project_path),
            env=engine_env(project_path),
            capture_output=True,
            text=True,
            timeout=60,
        )

        if says_turned_off(result.stderr):
            return turned_off_answer()

        default_output = str(project_path / "01_manuscript" / "export")
        tarball_dir = output_dir or default_output
        tarball_path = f"{tarball_dir}/manuscript.tar.gz"

        if result.returncode == 0:
            return {
                "success": True,
                "tarball_path": tarball_path,
                "message": "Manuscript exported for arXiv",
                "stdout": (
                    result.stdout[-2000:]
                    if len(result.stdout) > 2000
                    else result.stdout
                ),
            }
        else:
            return {
                "success": False,
                "exit_code": result.returncode,
                "stdout": (
                    result.stdout[-2000:]
                    if len(result.stdout) > 2000
                    else result.stdout
                ),
                "stderr": (
                    result.stderr[-2000:]
                    if len(result.stderr) > 2000
                    else result.stderr
                ),
                "error": f"Export failed with exit code {result.returncode}",
            }

    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "error": "Export timed out after 60 seconds",
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# EOF
