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

    # The web process prepares the worker request using its own package.
    # A local engine override can supply the matching reader for local previews.
    reader = Path("python/preview_preamble_inputs.py")
    scripts = package_scripts_dir(bundled=in_slot)
    if not in_slot and (scripts is None or not (scripts / reader).is_file()):
        scripts = package_scripts_dir(bundled=True)
    if scripts is None or not (scripts / reader).is_file():
        raise FileNotFoundError("Cannot find Writer's preview input reader")
    command = [
        sys.executable,
        "-B",
        str(scripts / reader),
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
