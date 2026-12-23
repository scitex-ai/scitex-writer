#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/article/_sources.py

"""Applications whose article bundles a user can open, and save, in Writer.

An application registers ONE object under the entry-point group
``scitex_writer.article_sources``::

    [project.entry-points."scitex_writer.article_sources"]
    my-app = "my_app.writer:SOURCE"

    class Source:
        def open(self, project, user, bundle_id):
            '''-> OpenBundle, or None: not there, or not this user's.'''
        def save(self, project, user, request):   # optional: without it, read-only
            '''-> an answer of the save contract (saved/refused/conflict/forbidden)'''

Writer knows the contract, never the application. ``project`` and ``user`` are
the host's own, signed-in ones; nothing a page sends can change them. What an
application raises, or answers in a wrong form, goes to the log; the caller
gets a :class:`SourceError` that says only what the user has to know.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from importlib import metadata
from typing import Any, Iterable

from scitex_logging import getLogger

from ._bundle import validate_bundle
from ._save import (
    SAVE_SCHEMA_ID,
    removed_claims,
    validate_save_answer,
    validate_save_request,
)

GROUP = "scitex_writer.article_sources"
logger = getLogger(__name__)

#: A path on this site. Browsers drop tabs and line breaks in an address and read
#: a backslash as a slash, so "/<tab>/other.site" would leave it.
_LOCAL_PATH = re.compile(r"/(?!/)[^\s\x00-\x1f\x7f\\]*")


class SourceError(RuntimeError):
    """The application cannot be used; ``code`` tells the page what to say.

    ``ambiguous``: two applications have this name. ``failed``: nothing could be
    read. ``unknown``: the application did not say whether it saved, so the user
    must look before saving again.
    """

    def __init__(self, code: str, detail: str):
        self.code = code
        super().__init__(detail)


class SaveRequestError(ValueError):
    """The request is malformed; ``problems`` lists every finding."""

    def __init__(self, problems: list[str]):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


@dataclass(frozen=True)
class OpenBundle:
    """One version of a bundle, as its application shows it to this user."""

    bundle: dict
    version: str
    can_edit: bool = False
    #: The application's own PDF of this version: a path on this site.
    pdf_url: str | None = None


@dataclass(frozen=True)
class Saved:
    """A well-formed answer, and the numbers Writer itself found to be gone."""

    answer: dict
    expected_removed: list[str] | None = None
    #: Writer answered by itself; the application was not asked.
    by_writer: bool = False

    @property
    def removed_differ(self) -> bool:
        """The save stands, but the two lists of removed numbers do not agree."""
        return (
            self.answer["kind"] == "saved"
            and self.expected_removed is not None
            and sorted(self.answer["removed_claims"]) != self.expected_removed
        )


@dataclass(frozen=True)
class Confirm:
    """Nothing was sent: the user must first agree that these numbers go."""

    removed: list[str]


def find_source(name: str, entry_points: Iterable | None = None) -> Any | None:
    """The object registered as ``name``; ``None`` if no application has it."""
    if entry_points is None:
        entry_points = metadata.entry_points(group=GROUP)
    found = [entry for entry in entry_points if entry.name == name]
    if not found:
        return None
    if len(found) > 1:
        values = ", ".join(sorted(entry.value for entry in found))
        logger.error("[Writer] article source %r is registered twice: %s", name, values)
        raise SourceError("ambiguous", f"Two applications are registered as {name!r}")
    try:
        return found[0].load()
    except Exception as error:  # an application's import may fail in any way
        logger.exception("[Writer] article source %r cannot be loaded", name)
        raise SourceError("failed", "The application cannot be loaded") from error


def _open_problem(opened: Any) -> str:
    if not isinstance(opened, OpenBundle):
        return f"open() gave {type(opened).__name__}, not OpenBundle"
    if not isinstance(opened.version, str) or not opened.version:
        return "open() gave no version"
    url = opened.pdf_url
    if url is not None and (not isinstance(url, str) or not _LOCAL_PATH.fullmatch(url)):
        return "pdf_url is not a path on this site"
    return "; ".join(validate_bundle(opened.bundle))


def open_bundle(
    source: Any, project: Any, user: Any, bundle_id: str
) -> OpenBundle | None:
    """The bundle as its application shows it to ``user``.

    ``None`` means not there OR not this user's. The two are never told apart,
    so that nobody can find out which bundles exist.
    """
    try:
        opened = source.open(project, user, bundle_id)
    except Exception as error:
        logger.exception("[Writer] an article source failed to open a bundle")
        raise SourceError("failed", "The article cannot be opened") from error
    if opened is None:
        return None
    if problem := _open_problem(opened):
        logger.error("[Writer] an article source opened a bad bundle: %s", problem)
        raise SourceError("failed", "The article cannot be opened")
    return opened


def may_save(source: Any, opened: OpenBundle) -> bool:
    """Whether the page offers editing. The application still decides on save."""
    return opened.can_edit is True and callable(getattr(source, "save", None))


def save_bundle(
    source: Any,
    project: Any,
    user: Any,
    request: Any,
    confirmed_removed: Iterable[str] = (),
) -> Saved | Confirm | None:
    """Hand a save request to the application; ``None`` as in :func:`open_bundle`.

    Numbers whose evidence would go must be in ``confirmed_removed``, else
    nothing is sent and the answer is :class:`Confirm`.
    """
    if problems := validate_save_request(request):
        raise SaveRequestError(problems)
    opened = open_bundle(source, project, user, request["bundle_id"])
    if opened is None:
        return None
    if not may_save(source, opened):
        return Saved(
            {
                "schema": SAVE_SCHEMA_ID,
                "kind": "forbidden",
                "reason": "This article can only be read here.",
            },
            by_writer=True,
        )
    if opened.version != request["base_version"]:
        # What a save would take away can only be told on the current version.
        # The application still checks: somebody may save between here and there.
        return Saved(
            {
                "schema": SAVE_SCHEMA_ID,
                "kind": "conflict",
                "current_version": opened.version,
                "reason": "There is a newer version of this article.",
            },
            by_writer=True,
        )
    if problems := validate_save_request(request, opened.bundle):
        raise SaveRequestError(problems)
    expected = removed_claims(opened.bundle, request["changes"])
    if not set(expected) <= set(confirmed_removed):
        return Confirm(expected)
    try:
        answer = source.save(project, user, request)
    except Exception as error:
        logger.exception("[Writer] an article source failed to save")
        raise SourceError(
            "unknown", "It is not known whether this was saved"
        ) from error
    if problems := validate_save_answer(answer, request):
        logger.error("[Writer] an article source gave a bad answer: %s", problems)
        raise SourceError("unknown", "It is not known whether this was saved")
    saved = Saved(answer, expected)
    if saved.removed_differ:
        logger.warning(
            "[Writer] removed numbers differ: application %s, Writer %s",
            answer["removed_claims"],
            expected,
        )
    return saved


# EOF
