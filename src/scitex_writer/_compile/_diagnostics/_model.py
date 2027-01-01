#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_diagnostics/_model.py

"""The closed set of compile-problem causes and the diagnostic record."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Optional

from .._turned_off import TURNED_OFF

UNDEFINED_CONTROL_SEQUENCE = "undefined-control-sequence"
MISSING_PACKAGE = "missing-package"
UNICODE_CHAR_NOT_SET_UP = "unicode-char-not-set-up"
MISSING_FILE = "missing-file"
BIBTEX_ERROR = "bibtex-error"
BIBER_ERROR = "biber-error"
CITATION_UNDEFINED = "citation-undefined"
REFERENCE_UNDEFINED = "reference-undefined"
RUNAWAY_ARGUMENT = "runaway-argument"
EMERGENCY_STOP = "emergency-stop"
OVERFULL_ONLY_WARNING = "overfull-only-warning"
TIMEOUT = "timeout"
ENGINE_NOT_FOUND = "engine-not-found"
#: A pre-compile provenance rule (run_provenance_checks.sh) at error level
#: found a violation; the compile never reached LaTeX.
PROVENANCE_CHECK_FAILED = "provenance-check-failed"
CLAIMS_RENDER_FAILED = "claims-render-failed"
#: An older claims.json, and nobody has run `claims migrate` yet.
CLAIMS_IN_OLD_FILE = "claims-in-old-file"
VERSION_STAMP_FAILED = "version-stamp-failed"
#: The engine around LaTeX failed: the server's fault (_server_side.py).
ENGINE_FAILED = "engine-failed"
DISK_FULL = "disk-full"
#: A step that looks at the author's work stopped the compile.
CHECK_FAILED = "check-failed"
#: The text names a file outside the project.
INPUT_REFUSED = "input-refused"
#: The PDF lacks a letter of the text: no font has it.
MISSING_CHARACTER = "missing-character"
#: Japanese, Chinese or Korean letters: the server lacks what prints them, or
#: the journal's template cannot.
LETTERS_NOT_INSTALLED = "letters-not-installed"
LETTERS_NOT_IN_TEMPLATE = "letters-not-in-template"
UNKNOWN = "unknown"

CAUSE_CLASSES = (
    UNDEFINED_CONTROL_SEQUENCE,
    MISSING_PACKAGE,
    UNICODE_CHAR_NOT_SET_UP,
    MISSING_FILE,
    BIBTEX_ERROR,
    BIBER_ERROR,
    CITATION_UNDEFINED,
    REFERENCE_UNDEFINED,
    RUNAWAY_ARGUMENT,
    EMERGENCY_STOP,
    OVERFULL_ONLY_WARNING,
    TIMEOUT,
    ENGINE_NOT_FOUND,
    PROVENANCE_CHECK_FAILED,
    CLAIMS_RENDER_FAILED,
    CLAIMS_IN_OLD_FILE,
    VERSION_STAMP_FAILED,
    ENGINE_FAILED,
    DISK_FULL,
    CHECK_FAILED,
    INPUT_REFUSED,
    MISSING_CHARACTER,
    LETTERS_NOT_INSTALLED,
    LETTERS_NOT_IN_TEMPLATE,
    TURNED_OFF,
    UNKNOWN,
)

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"


@dataclass(frozen=True)
class LatexDiagnostic:
    """One problem found in a compile, located and explained."""

    cause: str
    severity: str
    message: str
    hint: str
    context: str = ""
    file: Optional[str] = None
    line: Optional[int] = None

    @property
    def location(self) -> str:
        if self.file and self.line:
            return f"{self.file}:{self.line}"
        return self.file or ""

    @property
    def is_error(self) -> bool:
        return self.severity == SEVERITY_ERROR

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Rule:
    """A message pattern and the hint template its named groups fill in."""

    cause: str
    pattern: re.Pattern
    hint: str

    def fill_hint(self, fields: dict) -> str:
        return fill_hint(self.hint, fields)


def fill_hint(template: str, fields: dict) -> str:
    values = {key: value for key, value in fields.items() if value is not None}
    values.setdefault("command", "This command")
    try:
        return template.format(**values)
    except (KeyError, IndexError):
        return template


__all__ = [
    "CAUSE_CLASSES",
    "LatexDiagnostic",
    "Rule",
    "SEVERITY_ERROR",
    "SEVERITY_WARNING",
    "fill_hint",
]

# EOF
