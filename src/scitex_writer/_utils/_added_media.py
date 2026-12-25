#!/usr/bin/env python3
# File: src/scitex_writer/_utils/_added_media.py

"""Is the data of an added table or figure linked or copied?

A file in the project's ``scripts/`` was made by the author's code. It is linked,
as the editor does it: made again, it reaches the next compile. Any other file is
copied, so that the paper holds what it needs. An author may have switched on the
rule that a compile takes only links (``media_provenance: error``); then the
answer says at once that this copy will be refused, and not only the compile.
"""

import importlib.util
from pathlib import Path
from typing import Optional, Union

from ..workspace_layout import EngineNotFoundError, engine_root

PathLike = Union[str, Path]


def link_target(source: Optional[PathLike], workspace: Path) -> Optional[Path]:
    """The file to link to, when ``source`` is in ``scripts/`` of the project."""
    from .._ports.project_figures import project_root_of

    if source is None:
        return None
    real = Path(source).resolve()
    folders = [(top / "scripts").resolve() for top in (workspace, project_root_of(workspace))]
    if real.is_file() and any(real.is_relative_to(folder) for folder in folders):
        return real
    return None


def differs_from(source: Path, content: str) -> bool:
    """Whether ``content`` is not the text of ``source`` (line ends do not count)."""
    given = content.replace("\r\n", "\n").replace("\r", "\n")
    try:
        return source.read_text(encoding="utf-8") != given
    except (OSError, UnicodeDecodeError):
        return True


def copy_is_refused(workspace: Path) -> Optional[str]:
    """What to tell an author whose compile will not take a copy; None otherwise."""
    from .._ports.project_figures import project_root_of

    try:
        path = engine_root() / "scripts" / "python" / "_severity.py"
    except EngineNotFoundError:
        return None
    spec = importlib.util.spec_from_file_location("_writer_severity", path)
    severity = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(severity)
    level = severity.resolve_level(
        "media_provenance", None, workspace,
        default="off", env_var="SCITEX_WRITER_MEDIA_PROVENANCE",
    )  # fmt: skip
    if level != "error":
        return None
    return (
        "The next compile will stop at this copy: your setting media_provenance is "
        "error, so it takes only links to files in scripts/. Put the file into "
        f"{project_root_of(workspace) / 'scripts'} and add it from there."
    )


# EOF
