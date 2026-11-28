#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_rest/_bundle.py

"""Validate an uploaded LaTeX source bundle before it reaches the spool.

Nothing here trusts the caller: every path is a relative POSIX path over a
closed character set and a closed extension list, sizes and counts are
capped, and text sources that ask TeX to run a program are refused. Shell
escape is also disabled in the worker (``-no-shell-escape``,
``shell_escape=f``) and the worker runs in a sandbox without network; the
primitive scan is defence in depth, not the boundary — TeX can rebuild a
control sequence from character codes, so no scan is complete.
"""

from __future__ import annotations

import base64
import binascii
import re

from scitex_sdk.app.api_exec import ApiProblem

#: Extensions a bundle may contain; anything else is refused.
TEXT_EXTENSIONS = (".tex", ".bib", ".bst", ".cls", ".sty", ".bbx", ".cbx")
DATA_EXTENSIONS = (".txt", ".csv", ".dat")
BINARY_EXTENSIONS = (".png", ".jpg", ".jpeg", ".pdf", ".eps")
ALLOWED_EXTENSIONS = TEXT_EXTENSIONS + DATA_EXTENSIONS + BINARY_EXTENSIONS
#: Hard caps for members and paid callers; the public profile is stricter.
MEMBER_MAX_FILES = 1000
MEMBER_MAX_BUNDLE_BYTES = 100_000_000
MAX_PATH_LENGTH = 255
MAX_DEPTH = 8
_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")
#: Sources that ask TeX to run a program or open a pipe.
FORBIDDEN = (
    ("write18", re.compile(r"\\(?:immediate\s*)?\\?write\s*18")),
    ("lua", re.compile(r"\\(?:directlua|latelua|luaexec|luadirect)\b")),
    ("shellesc", re.compile(r"\\(?:ShellEscape|DelayedShellEscape)\b")),
    ("pipe", re.compile(r"\\(?:input|include|openin|openout)\b\s*(?:\S*?=)?\s*[{\"\s]*\|")),
    ("caret-escape", re.compile(r"\^\^5[cC]")),
)


def _invalid(detail: str, field: str = "files") -> ApiProblem:
    return ApiProblem(
        400,
        "writer.invalid_bundle",
        detail,
        errors=[{"field": field, "code": "invalid", "message": detail}],
    )


def check_path(path) -> str:
    """``path`` if it is a safe relative POSIX path with an allowed extension."""
    if not isinstance(path, str) or not path:
        raise _invalid("every file needs a non-empty string path")
    if len(path) > MAX_PATH_LENGTH:
        raise _invalid(f"path longer than {MAX_PATH_LENGTH} characters")
    if "\x00" in path or "\\" in path:
        raise _invalid(f"path {path!r} contains a NUL or a backslash")
    if path.startswith("/"):
        raise _invalid(f"path {path!r} is absolute; paths are relative")
    segments = path.split("/")
    if len(segments) > MAX_DEPTH:
        raise _invalid(f"path {path!r} is nested deeper than {MAX_DEPTH}")
    for segment in segments:
        if segment in ("", ".", ".."):
            raise _invalid(f"path {path!r} has an empty, '.' or '..' segment")
        if segment.startswith(".") or not _SEGMENT_RE.match(segment):
            raise _invalid(
                f"path {path!r}: segments are [A-Za-z0-9._-], no leading '.'"
            )
    if not path.lower().endswith(ALLOWED_EXTENSIONS):
        raise _invalid(
            f"path {path!r}: allowed extensions are {', '.join(ALLOWED_EXTENSIONS)}"
        )
    return path


def scan_source(path: str, data: bytes) -> None:
    """Refuse a text source that uses a program-running primitive."""
    if not path.lower().endswith(TEXT_EXTENSIONS + DATA_EXTENSIONS):
        return
    text = data.decode("latin-1")
    for name, pattern in FORBIDDEN:
        if pattern.search(text):
            raise ApiProblem(
                422,
                "writer.forbidden_primitive",
                f"{path} uses a primitive that runs programs or opens pipes "
                f"({name}); shell escape is not available",
                errors=[{"field": "files", "code": name, "message": path}],
            )


def caps(limits) -> tuple:
    """``(max_files, max_bundle_bytes)`` for this call."""
    if limits is None:
        return MEMBER_MAX_FILES, MEMBER_MAX_BUNDLE_BYTES
    return (
        int(limits.get("max_files") or MEMBER_MAX_FILES),
        int(limits.get("max_bundle_bytes") or MEMBER_MAX_BUNDLE_BYTES),
    )


def _too_large(detail: str, limit: str, cap: int) -> ApiProblem:
    return ApiProblem(
        413, "writer.bundle_too_large", detail, extra={"limit": limit, limit: cap}
    )


def validate_bundle(files, main, limits=None) -> list:
    """The validated bundle as ``[(path, bytes), ...]``; refuses with ApiProblem."""
    max_files, max_bytes = caps(limits)
    if not isinstance(files, list) or not files:
        raise _invalid("files must be a non-empty array")
    if len(files) > max_files:
        raise _too_large(
            f"{len(files)} files; at most {max_files}", "max_files", max_files
        )
    out, seen, total = [], set(), 0
    for entry in files:
        if not isinstance(entry, dict) or set(entry) != {"path", "content_base64"}:
            raise _invalid("each file is exactly {path, content_base64}")
        path = check_path(entry["path"])
        if path in seen:
            raise _invalid(f"path {path!r} appears twice")
        seen.add(path)
        content = entry["content_base64"]
        if not isinstance(content, str):
            raise _invalid(f"{path}: content_base64 must be a string")
        if (len(content) * 3) // 4 > max_bytes:
            raise _too_large(
                f"the bundle exceeds {max_bytes} bytes", "max_bundle_bytes", max_bytes
            )
        try:
            data = base64.b64decode(content, validate=True)
        except (binascii.Error, ValueError):
            raise _invalid(f"{path}: content_base64 is not valid base64") from None
        total += len(data)
        if total > max_bytes:
            raise _too_large(
                f"the bundle exceeds {max_bytes} bytes", "max_bundle_bytes", max_bytes
            )
        scan_source(path, data)
        out.append((path, data))
    for path in seen:
        parts = path.split("/")
        for depth in range(1, len(parts)):
            if "/".join(parts[:depth]) in seen:
                prefix = "/".join(parts[:depth])
                raise _invalid(f"{path!r} is nested under the file {prefix!r}")
    if not isinstance(main, str) or not main.endswith(".tex"):
        raise _invalid("main must be the path of a .tex file", field="main")
    if main not in seen:
        raise _invalid(f"main {main!r} is not one of the files", field="main")
    return out


__all__ = [
    "ALLOWED_EXTENSIONS",
    "FORBIDDEN",
    "MEMBER_MAX_BUNDLE_BYTES",
    "MEMBER_MAX_FILES",
    "caps",
    "check_path",
    "scan_source",
    "validate_bundle",
]

# EOF
