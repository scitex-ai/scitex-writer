"""scitex-scholar CLI shell-out helpers.

Writer's UI renders the **Enrich bibliography** button unconditionally.
On click, the handler shells out to ``scitex-scholar`` if the binary is
on PATH, otherwise returns an install-help message. No Python import
coupling to scitex-scholar.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Callable, Optional


#: ``python -m <argv[1]>`` that finds installed modules only.
_RUN_INSTALLED = (
    "import sys; sys.path[:] = [p for p in sys.path if p]; import runpy; "
    "del sys.argv[0]; "
    "runpy.run_module(sys.argv[0], run_name='__main__', alter_sys=True)"
)


def scholar_cli_on_path(
    which: Optional[Callable[[str], Optional[str]]] = None,
    module_check: Optional[Callable[[], bool]] = None,
) -> bool:
    """Return True if the scholar CLI (or its python module) is reachable.

    ``which`` defaults to :func:`shutil.which` and ``module_check`` to
    :func:`_python_module_available`; both are exposed so callers and
    tests can inject alternates without patching module internals.
    """
    which = which or shutil.which
    module_check = module_check or _python_module_available
    return which("scitex-scholar") is not None or module_check()


def _python_module_available() -> bool:
    """Fallback: `python -m scitex_scholar` works even without a console script."""
    try:
        import scitex_scholar  # noqa: F401

        return True
    except ImportError:
        return False


def _command_prefix() -> list[str]:
    cli = shutil.which("scitex-scholar")
    if cli:
        return [cli]
    import sys

    # `-m` would look in the working directory first, and that is the
    # project's folder.
    return [sys.executable, "-c", _RUN_INSTALLED, "scitex_scholar"]


def enrich_bib(
    bib_path: Path,
    project_name: str,
    timeout_s: int = 600,
    cli_available: Optional[Callable[[], bool]] = None,
    *,
    cwd: Optional[Path] = None,
    scitex_dir: Optional[Path] = None,
    hosted: bool = False,
) -> tuple[bool, str]:
    """Run ``scitex-scholar bibtex enrich --bibtex <bib> --project <name>``.

    Metadata-only enrichment: the bib's papers are resolved and saved into the
    scholar library under ``<name>``; the bib file itself is not rewritten, so
    the manuscript's cite keys stay valid.

    Returns ``(ok, combined_stdout_stderr)``. Pass ``bib_path`` RELATIVE to
    ``cwd`` so the output never names a server path. ``scitex_dir`` points
    scholar at a user's ``.scitex`` (hosted: the host user home, never the
    service account's). ``hosted`` selects user-facing wording without
    shell instructions.

    ``cli_available`` defaults to :func:`scholar_cli_on_path`; exposed so
    tests can exercise the not-installed branch without uninstalling the
    real scholar package.
    """
    cli_available = cli_available or scholar_cli_on_path
    if not cli_available():
        if hosted:
            return False, "Enrichment is not available on this server."
        return (
            False,
            "scitex-scholar is not installed. Run `pip install scitex-scholar` "
            "(or `uv pip install 'scitex-writer[all]'`) then click again.",
        )
    cmd = _command_prefix() + [
        "bibtex",
        "enrich",
        "--bibtex",
        str(bib_path),
        "--project",
        project_name,
    ]
    env = None
    if scitex_dir is not None:
        import os

        env = {**os.environ, "SCITEX_DIR": str(scitex_dir)}
    try:
        r = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            cwd=str(cwd) if cwd is not None else None,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return False, f"Enrichment timed out after {timeout_s}s"
    except OSError:
        return False, "Could not start scitex-scholar on this server."
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode != 0 and "No such command" in out:
        return False, "Enrichment needs a newer scitex-scholar on this server."
    return r.returncode == 0, out


def link_project_tree(project_dir: Path, timeout_s: int = 30) -> tuple[bool, str]:
    """Idempotently run ``scitex-scholar link-project-tree <project_dir>``."""
    if not scholar_cli_on_path():
        return False, "scitex-scholar not installed"
    cmd = _command_prefix() + ["link-project-tree", str(project_dir)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
        return r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return False, f"link-project-tree timed out after {timeout_s}s"
    except OSError as exc:
        return False, f"Could not run scitex-scholar: {exc}"
