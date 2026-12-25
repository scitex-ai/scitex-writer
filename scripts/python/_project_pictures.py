#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_project_pictures.py
# Purpose: \includegraphics{figures/x.pdf} for a picture in the project's main
#          folder, in a full compile (rules: scitex_writer/_compile/_project_images.py).

import importlib.util
import sys
from pathlib import Path

import _confine_rule

_NAME = "_stxw_project_images"


def load():
    """The package's ``_project_images`` module (loaded once per process)."""
    if _NAME in sys.modules:
        return sys.modules[_NAME]
    path = _confine_rule.rule_file().with_name("_project_images.py")
    spec = importlib.util.spec_from_file_location(_NAME, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[_NAME] = module
    spec.loader.exec_module(module)
    return module


def link_project_pictures(text: str, base_tex: Path) -> str:
    """``text``, the flattened document of ``base_tex``, with its pictures found."""
    rule = _confine_rule.load()
    document = Path(base_tex).resolve().parent
    root = rule.confinement_root(document.parent)
    return load().link_project_pictures(
        text,
        document.parent,
        f"{document.name}/contents/figures/compiled/from_project",
        lambda path: rule.outside_target(path, root) is not None,
    )


# EOF
