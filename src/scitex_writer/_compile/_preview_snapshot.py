"""Capture section preview inputs without changing the server's working folder."""

import json
import subprocess
import sys
from pathlib import Path

# Project files holding generated macros that a section may use.
PROJECT_PREAMBLE_FILES = ("00_shared/claims_rendered.tex",)


def snapshot_location(workspace: Path, in_slot: bool) -> Path:
    if not in_slot and workspace.parts[-2:] == (".scitex", "writer"):
        return Path(".scitex/writer")
    return Path(".")


def fingerprint_preamble(workspace, document, body, color, in_slot, target=None):
    """Return the input key and optionally stage the captured bytes for replay."""
    from ..workspace_layout import package_scripts_dir

    scripts = package_scripts_dir()
    if scripts is None:
        raise FileNotFoundError("Cannot find Writer's preview input reader")
    command = [
        sys.executable,
        "-B",
        str(scripts / "python" / "preview_preamble_inputs.py"),
        str(workspace),
        document,
        color,
        "slot" if in_slot else "local",
    ]
    if target is not None:
        command.append(str(target))
    try:
        result = subprocess.run(
            command,
            input=json.dumps(body),
            capture_output=True,
            text=True,
            cwd=workspace,
            timeout=30,
            check=True,
        )
    except subprocess.SubprocessError as error:
        raise OSError("Could not read the preview input files") from error
    return json.loads(result.stdout)
