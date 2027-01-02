r"""Find literal TeX inputs left for the section preview's TeX process."""

import os
import re
import stat
from pathlib import Path

from _confine_rule import load
from _input_sites import in_comment

_INPUT = re.compile(r"\\input\s*\{([^{}#$\\\x00]+)\}")
MAX_BYTES = 8 * 1024**2
MAX_INPUTS = 20_000


def deferred_inputs(text, read):
    r"""Yield each relative input and its contents without expanding it in place.

    Retained names are relative to TeX's compile directory, including nested
    inputs. Missing files stay in the document for TeX to handle. The reader
    takes care of confinement and the input budget.
    """
    seen = set()
    pending = [text]
    while pending:
        for line in pending.pop().splitlines():
            for match in _INPUT.finditer(line):
                if in_comment(line, match.start()):
                    continue
                written = Path(match.group(1))
                if written.is_absolute() or ".." in written.parts or not written.name:
                    continue
                name = written if written.suffix else written.with_suffix(".tex")
                if name.suffix.lower() != ".tex" or name in seen:
                    continue
                seen.add(name)
                if len(seen) > MAX_INPUTS:
                    raise ValueError("preview input count exceeded")
                try:
                    content = read(name)
                except (FileNotFoundError, NotADirectoryError):
                    continue
                yield name, content
                pending.append(
                    content
                    if isinstance(content, str)
                    else content.decode("utf-8", errors="replace")
                )


def stage_deferred_inputs(text, workspace, output):
    """Copy literal TeX inputs to their relative names in the private build."""
    remaining = MAX_BYTES
    confine = load()

    def read(name):
        nonlocal remaining
        with os.fdopen(
            os.open(workspace / name, os.O_RDONLY | os.O_NONBLOCK), "rb"
        ) as stream:
            real = Path(os.readlink(f"/proc/self/fd/{stream.fileno()}"))
            if str(real).endswith(" (deleted)") or not real.is_relative_to(
                workspace.resolve()
            ):
                raise confine.InputPathRefused([str(name)])
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise FileNotFoundError(name)
            data = stream.read(remaining + 1)
        remaining -= len(data)
        if remaining < 0:
            raise ValueError("preview input size exceeded")
        return data

    for name, data in deferred_inputs(text, read):
        target = output.parent / name
        if target == output:
            raise FileExistsError(f"Preview input conflicts with the output: {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(data)
