#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/sections/__init__.py

"""A section of a paper on a site, read and written together with people.

``address`` is the one a browser shows for the paper, ``section`` the file in
it. The key of the account you write for stands in ``SCITEX_WRITER_KEY``.
"""

from __future__ import annotations

import asyncio as _asyncio
import os as _os

_KEY = "SCITEX_WRITER_KEY"


def read(address: str, section: str) -> dict:
    """The text as all who write in it have it now."""

    async def work(hand):
        return {"content": await hand.read()}

    return _visit(address, section, work)


def write(
    address: str,
    section: str,
    words: str,
    after: str = "",
    instead_of: str = "",
    stay: float = 0,
    dry_run: bool = False,
) -> dict:
    """Type ``words``, seen by all who have the section open.

    They come behind ``after``, in the place of ``instead_of``, or at the end.
    Those words must be there exactly once. It succeeds when the site has said
    that the text is in the file. The cursor stays for ``stay`` seconds more.
    ``dry_run`` asks the site for the place and the right to write, and types nothing.
    """
    if after and instead_of:
        return _refused("Say after or instead_of, not both")
    if not words and not instead_of:
        return _refused("There is nothing to write")

    async def work(hand):
        if dry_run:
            await hand.find(after=after, instead_of=instead_of)
            return {}
        await hand.write(words, after=after, instead_of=instead_of)
        await _asyncio.sleep(stay)
        return {}

    return _visit(address, section, work)


def _visit(address, section, work) -> dict:
    try:
        from .._together._ai import NotWritten, visit
    except ImportError:
        return _refused(
            "Writing together is not installed: pip install 'scitex-writer[all]'"
        )
    try:
        return {
            "success": True,
            **visit(address, section, _os.environ.get(_KEY), work),
        }
    except NotWritten as refusal:
        return _refused(str(refusal))


def _refused(reason: str) -> dict:
    return {"success": False, "error": reason}


__all__ = ["read", "write"]

# EOF
