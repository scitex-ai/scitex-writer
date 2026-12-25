#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: 2026-01-20
# File: src/scitex_writer/_mcp/utils.py

"""Utility functions for SciTeX Writer MCP handlers."""

import subprocess
import time
from pathlib import Path

from scitex_logging import getLogger

from ..workspace_layout import (
    NotAWriterWorkspaceError,
    misplaced_notice,
    resolve_workspace,
)

logger = getLogger(__name__)


_DOCUMENTS = (
    "00_shared", "01_manuscript", "02_supplementary", "03_revision",
    "config/config_manuscript.yaml",
)  # fmt: skip
_told: set = set()


def resolve_project_path(project_dir: str) -> Path:
    """The writer folder of the project a caller named, as an absolute path.

    The one way for every command, function and MCP tool, and the same as the
    compile's: the project folder and its ``.scitex/writer`` both lead there. A
    folder with documents of its own is taken as it is. An existing folder with
    neither raises ``NotAWriterWorkspaceError``: nothing may be written there.

    Files that an older writer put beside the writer folder are named once.
    """
    path = Path(project_dir).absolute().resolve()
    try:
        workspace = resolve_workspace(path).resolve()
    except NotAWriterWorkspaceError:
        if not path.exists() or any((path / name).exists() for name in _DOCUMENTS):
            return path
        raise
    if workspace != path and path not in _told:
        _told.add(path)
        notice = misplaced_notice(path)
        if notice:
            logger.warning(notice)
    return workspace


def engine_subprocess_env(project_dir, engine=None, extra_env=None) -> dict:
    """The environment of ONE compile's engine subprocess.

    A fresh dict: this process's ``os.environ`` is never modified. ``engine``
    selects the LaTeX engine; ``extra_env`` overrides keys, and a ``None``
    value REMOVES the key (a hub without a project store must not hand the
    engine its own ``SCITEX_STORE_DSN``).
    """
    from ..workspace_layout import engine_env

    env = engine_env(project_dir)
    if engine:
        env["SCITEX_WRITER_ENGINE"] = engine
    for key, value in (extra_env or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


def run_compile_script(
    project_dir: Path,
    doc_type: str,
    timeout: int | None = None,
    no_figs: bool = False,
    no_tables: bool = False,
    no_diff: bool = False,
    draft: bool = False,
    dark_mode: bool = False,
    quiet: bool = False,
    verbose: bool = False,
    track_changes: bool = False,
    engine: str | None = None,
    extra_env: dict | None = None,
) -> dict:
    """Run compile.sh script with specified options.

    ``extra_env`` is applied to the ENGINE SUBPROCESS's environment only (this
    process's environment is never modified, so concurrent compiles in one
    server process do not see each other's values); a ``None`` value removes
    that key from the child.

    Every call leaves records in the workspace event log
    (:mod:`scitex_writer._compile._event_log`): an ``attempt`` first, then
    exactly one of ``success`` / ``failure`` / ``refusal``. A missing
    compile.sh is a REFUSAL (the engine was never started); everything after
    the subprocess launches is a failure or a success.
    """
    from .._compile._artifacts import _doc_latex_log
    from .._compile._confine import InputPathRefused
    from .._compile._diagnostics import (
        diagnose_compile,
        diagnose_exception,
        explain_reason,
    )
    from .._compile._diagnostics._rules import MISSING_COMPILE_SCRIPT_HINT
    from .._compile._event_log import (
        EVENT_ATTEMPT,
        EVENT_FAILURE,
        EVENT_REFUSAL,
        EVENT_SUCCESS,
        new_attempt_id,
        record_event,
    )
    from .._compile._slot_words import LINK_OUTSIDE, PLACE_LOST
    from .._compile._slots import (
        NO_HISTORY_NOTE,
        SLOT_SECONDS,
        SlotUnavailable,
        configured_slots,
        run_in_slot,
    )
    from .._compile._timeout import resolve_timeout
    from .._compile._turned_off import (
        compiling_is_off,
        says_turned_off,
        turned_off_answer,
    )
    from .._compile._verdict import compile_verdict
    from ..workspace_layout import EngineNotFoundError, engine_root

    if compiling_is_off():
        return turned_off_answer(project_dir, doc_type)
    # A server's compile places run the engine outside this process (_slots).
    slots = configured_slots()

    # None: scaled to the manuscript's claim count (_compile/_timeout.py).
    timeout = resolve_timeout(project_dir, timeout)
    if slots:
        timeout = min(timeout, int(SLOT_SECONDS))
    attempt_id = new_attempt_id()
    record_event(
        project_dir,
        EVENT_ATTEMPT,
        doc_type=doc_type,
        entry_point="mcp",
        attempt_id=attempt_id,
        detail=f"compile.sh {doc_type}",
        extra={"engine": engine, "draft": draft, "timeout_s": timeout},
    )

    # The ENGINE is the installed package; the project holds only content. A
    # project created before 2.49 may still carry a vendored compile.sh and
    # scripts/ -- they are ignored, so `pip install -U scitex-writer` is the
    # whole upgrade (scitex_writer.workspace_layout).
    refusal = None
    try:
        compile_script = engine_root() / "compile.sh"
        if not compile_script.is_file():
            refusal = f"compile.sh not found in the writer engine at {compile_script}"
    except EngineNotFoundError as exc:
        compile_script, refusal = None, str(exc)
    if refusal is None and not (Path(project_dir) / "00_shared").is_dir():
        refusal = (
            f"{project_dir} is not a writer workspace (no 00_shared/). Pass the "
            "workspace (<project>/.scitex/writer) or create it with "
            "scitex_writer.ensure_workspace(<project root>)."
        )
    if refusal is not None:
        record_event(
            project_dir,
            EVENT_REFUSAL,
            reason="workspace-missing",
            doc_type=doc_type,
            entry_point="mcp",
            attempt_id=attempt_id,
            detail=refusal,
        )
        return {
            "success": False,
            "reason": "workspace-missing",
            "error": refusal,
            "diagnostics": diagnose_exception(
                refusal, cause="missing-file", hint=MISSING_COMPILE_SCRIPT_HINT
            ),
        }

    # Build command
    start = ["env", "-u", "BASH_ENV", "/bin/bash", str(compile_script), doc_type]
    cmd = list(start)

    if no_figs:
        cmd.append("--no_figs")
    if no_tables:
        cmd.append("--no_tables")
    # The revision compares nothing, so its script has no such option.
    if no_diff and doc_type != "revision":
        cmd.append("--no_diff")
    if draft:
        cmd.append("--draft")
    if dark_mode:
        cmd.append("--dark_mode")
    if quiet:
        cmd.append("--quiet")
    if verbose:
        cmd.append("--verbose")
    if track_changes and doc_type == "revision":
        cmd.append("--track_changes")

    # Point the installed engine at this project; SCITEX_WRITER_ENGINE picks
    # the LaTeX engine (compile.sh reads it).
    env = engine_subprocess_env(project_dir, engine=engine, extra_env=extra_env)

    # One second of slack: some filesystems store mtimes at 1 s resolution.
    started_at = time.time() - 1.0
    try:
        if slots:
            # The project's history stays outside, so there is no earlier
            # version in the slot to compare with.
            flags = cmd[len(start) :]
            if doc_type != "revision" and not no_diff:
                flags = [*flags, "--no_diff"]
            result = run_in_slot(
                project_dir, doc_type, flags, env, timeout, slots=slots
            )
            if not no_diff:
                result.stdout = f"{result.stdout}\n{NO_HISTORY_NOTE}\n"
        else:
            result = subprocess.run(
                cmd,
                cwd=str(project_dir),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                env=env,
            )

        if says_turned_off(result.stderr):
            return turned_off_answer(project_dir, doc_type, attempt_id=attempt_id)

        # Determine output PDF path
        pdf_paths = {
            "manuscript": project_dir / "01_manuscript" / "manuscript.pdf",
            "supplementary": project_dir / "02_supplementary" / "supplementary.pdf",
            "revision": project_dir / "03_revision" / "revision.pdf",
        }
        output_pdf = pdf_paths.get(doc_type)
        stdout_tail = (
            result.stdout[-2_000:] if len(result.stdout) > 2_000 else result.stdout
        )
        stderr_tail = (
            result.stderr[-2_000:] if len(result.stderr) > 2_000 else result.stderr
        )

        diagnostics = diagnose_compile(
            project_dir,
            doc_type,
            exit_code=result.returncode,
            compile_failed=result.returncode != 0,
            stdout=result.stdout,
            stderr=result.stderr,
            started_at=started_at,
        )

        # THE VERDICT IS SHARED, NOT LOCAL (_compile/_verdict.py): the artifact
        # decides and the exit code only says how loud to be. This path used to
        # carry its own ladder, and it disagreed with the runner on exit 0
        # WITHOUT a PDF — the runner recorded `exit-zero-no-pdf` while this path
        # answered "compiled successfully" with `output_pdf: None`, i.e. the
        # false-success shape the June 2026 page-count incident asked us to
        # close. One rule, two callers, so the next divergence is not possible by
        # construction rather than by agreement.
        verdict = compile_verdict(
            result.returncode, output_pdf, _doc_latex_log(project_dir, doc_type)
        )

        if verdict.success:
            record_event(
                project_dir,
                EVENT_SUCCESS,
                doc_type=doc_type,
                entry_point="mcp",
                attempt_id=attempt_id,
                exit_code=result.returncode,
                output_pdf=output_pdf,
                pages=verdict.pages,
                detail=verdict.warning,
            )
            return {
                "success": True,
                "output_pdf": str(output_pdf),
                "exit_code": result.returncode,
                "stdout": stdout_tail,
                "stderr": stderr_tail,
                "warnings": [verdict.warning] if verdict.warning else [],
                "message": (
                    f"{doc_type.title()} compiled WITH WARNINGS"
                    if verdict.warning
                    else f"{doc_type.title()} compiled successfully"
                ),
                "diagnostics": diagnostics,
            }

        # Say WHY: the engine logs to stdout and LaTeX errors live in the doc
        # log, so a bare exit code reached the caller with errors: null.
        from .._compile._failure_summary import failure_summary

        errors = failure_summary(result.stdout, result.stderr, diagnostics)
        log_path = (diagnostics or {}).get("log_path")
        # ``error`` keeps its documented form; the reasons travel in ``errors``.
        error = f"Compilation failed with exit code {result.returncode}"
        record_event(
            project_dir,
            EVENT_FAILURE,
            reason=verdict.detail,
            doc_type=doc_type,
            entry_point="mcp",
            attempt_id=attempt_id,
            exit_code=result.returncode,
            output_pdf=output_pdf,
            errors=errors or None,
            stderr=result.stderr or stdout_tail,
            detail=f"{error}: {errors[0]}" if errors else error,
        )
        return {
            "success": False,
            "reason": verdict.detail,
            "exit_code": result.returncode,
            "stdout": stdout_tail,
            "stderr": stderr_tail,
            "error": error,
            "errors": errors,
            "log_path": log_path,
            "diagnostics": diagnostics,
        }

    except subprocess.TimeoutExpired as expired:
        # The PDF may already be written: the claim and archive steps run
        # after it. A PDF this run produced is a success with a warning.
        built = _timed_out_but_built(project_dir, doc_type, started_at, timeout)
        if built is not None:
            record_event(
                project_dir,
                EVENT_SUCCESS,
                doc_type=doc_type,
                entry_point="mcp",
                attempt_id=attempt_id,
                output_pdf=Path(built["output_pdf"]),
                pages=built["pages"],
                detail=built["warnings"][0],
            )
            return built
        error = (
            f"Compilation timed out after {timeout} seconds before the PDF was "
            "written. Pass a larger timeout (--timeout)."
        )
        record_event(
            project_dir,
            EVENT_FAILURE,
            reason="timeout",
            doc_type=doc_type,
            entry_point="mcp",
            attempt_id=attempt_id,
            detail=error,
            duration=float(timeout),
        )
        return {
            "success": False,
            "reason": "timeout",
            "error": error,
            "diagnostics": diagnose_compile(
                project_dir,
                doc_type,
                exit_code=None,
                compile_failed=True,
                stdout=_as_text(expired.stdout),
                stderr=_as_text(expired.stderr),
                started_at=started_at,
                timed_out_after_seconds=timeout,
            ),
        }
    except (SlotUnavailable, InputPathRefused) as refused:
        reason = getattr(refused, "reason", LINK_OUTSIDE)
        record_event(
            project_dir,
            EVENT_FAILURE if reason == PLACE_LOST else EVENT_REFUSAL,
            reason=reason,
            doc_type=doc_type,
            entry_point="mcp",
            attempt_id=attempt_id,
            detail=str(refused),
        )
        return {
            "success": False,
            "reason": reason,
            "error": str(refused),
            "diagnostics": diagnose_exception(
                str(refused), hint=explain_reason(reason)[1]
            ),
        }
    except Exception as e:
        record_event(
            project_dir,
            EVENT_FAILURE,
            reason="exception",
            doc_type=doc_type,
            entry_point="mcp",
            attempt_id=attempt_id,
            detail=f"{type(e).__name__}: {e}",
        )
        return {
            "success": False,
            "reason": "exception",
            "error": str(e),
            "diagnostics": diagnose_exception(e),
        }


def _timed_out_but_built(
    project_dir: Path, doc_type: str, started_at: float, timeout: int
) -> dict | None:
    """The success result of a run that timed out after writing its PDF, else None."""
    from .._compile._artifacts import _doc_latex_log
    from .._compile._timeout import fresh_pdf, timed_out_warning
    from .._compile._verdict import timed_out_verdict

    pdf = fresh_pdf(project_dir, doc_type, started_at)
    if pdf is None:
        return None
    verdict = timed_out_verdict(pdf, _doc_latex_log(project_dir, doc_type))
    if not verdict.success:
        return None
    warning = timed_out_warning(timeout)
    return {
        "success": True,
        "output_pdf": str(pdf),
        "pages": verdict.pages,
        "timed_out": True,
        "warnings": [warning],
        "message": f"{doc_type.title()} compiled WITH WARNINGS "
        "(timed out after the PDF was written)",
    }


def _as_text(output: bytes | str | None) -> str:
    if isinstance(output, bytes):
        return output.decode("utf-8", "replace")
    return output or ""


__all__ = ["resolve_project_path", "run_compile_script"]

# EOF
