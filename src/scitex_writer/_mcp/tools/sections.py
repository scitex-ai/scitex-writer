#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/tools/sections.py

"""MCP tools for a section that people write in at the same time."""

import asyncio

from fastmcp import FastMCP

from ... import sections


def register_tools(mcp: FastMCP) -> None:
    """Register the tools for shared sections."""

    @mcp.tool()
    async def writer_sections_read(address: str, section: str) -> dict:
        """Read a section on a site as all who write in it have it now.

        ``address`` is the one a browser shows for the paper, ``section`` the
        file, as 01_manuscript/contents/methods.tex. The key of the account
        stands in the environment as SCITEX_WRITER_KEY.
        """
        return await asyncio.to_thread(sections.read, address, section)

    @mcp.tool()
    async def writer_sections_write(
        address: str,
        section: str,
        words: str,
        after: str = "",
        instead_of: str = "",
    ) -> dict:
        """Type words into a section on a site while people write in it.

        They see your cursor and your name. The words come behind ``after``, in
        the place of ``instead_of``, or at the end. Those must be in the section
        exactly once: read it before. It succeeds when the text is in the file.
        """
        return await asyncio.to_thread(
            sections.write, address, section, words, after, instead_of
        )

    @mcp.tool()
    async def writer_sections_propose(
        address: str, section: str, instead_of: str, words: str
    ) -> dict:
        """Propose words in the place of others; a person takes them or not.

        The text stays as it is. Who has the section open sees the change in
        colour. ``instead_of`` must be in the section exactly once. Propose one
        sentence or paragraph at a time: each is taken or left by itself.
        """
        return await asyncio.to_thread(
            sections.propose, address, section, instead_of, words
        )


# EOF
