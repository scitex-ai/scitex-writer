#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_unwritten_rule.py
# Purpose: Hand the engine's Python scripts the package's one statement of what
#          nobody wrote yet (scitex_writer/_compile/_unwritten.py).

"""The rule for unwritten sections, loaded from its file beside the engine.

As for ``_confine_rule.py``: the scripts run under whatever ``python3`` the
caller has, so the standard-library-only module is loaded by its path.

Run as a program it prints the sections a document leaves out, one per line,
the heading and the file it is in with a tab between them::

    python3 _unwritten_rule.py <project_dir> <manuscript|supplementary>
"""

import importlib.util
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _confine_rule import rule_file  # noqa: E402

_NAME = "_stxw_unwritten_rule"
#: The letter to the reviewers is no paper: nothing is left out of it.
_DOCUMENTS = {"manuscript": "01_manuscript", "supplementary": "02_supplementary"}


def load():
    """The ``_unwritten`` module (loaded once per process)."""
    if _NAME in sys.modules:
        return sys.modules[_NAME]
    path = rule_file().with_name("_unwritten.py")
    spec = importlib.util.spec_from_file_location(_NAME, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[_NAME] = module
    spec.loader.exec_module(module)
    return module


def leave_out_unwritten(content, runtime=""):
    """``content`` as it is printed; what was left out is said in the log."""
    content, left_out = load().leave_out(content, runtime)
    if left_out:
        titles = ", ".join(section.title for section in left_out)
        print(f"INFO:     Left out of the PDF, nobody wrote it yet: {titles}")
    return content


def left_out_sections(project_dir, doc_type):
    """The sections of the document that are not printed yet."""
    from _expand_inputs import expand_inputs, runtime_text

    folder = _DOCUMENTS.get(doc_type)
    base = Path(project_dir).resolve() / str(folder) / "base.tex"
    if folder is None or not base.is_file():
        return []
    # "./" in the sources means the project.
    os.chdir(base.parent.parent)
    content = expand_inputs(base)
    return load().leave_out(content, runtime_text(content, base))[1]


if __name__ == "__main__":
    for section in left_out_sections(sys.argv[1], sys.argv[2]):
        print(f"{section.title}\t{section.file}")

# EOF
