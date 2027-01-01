"""The tools of a shared section inside a server that runs its own loop."""

import asyncio

import pytest

pytest.importorskip("fastmcp")
pytest.importorskip("pycrdt")
pytest.importorskip("autobahn")

from fastmcp import Client, FastMCP  # noqa: E402

from scitex_writer._mcp.tools import sections  # noqa: E402

PLACE = {"address": "http://127.0.0.1:1/", "section": "methods.tex"}


@pytest.mark.parametrize(
    "tool, words",
    [
        ("writer_sections_read", {}),
        ("writer_sections_write", {"words": "More."}),
        ("writer_sections_propose", {"instead_of": "Old.", "words": "New."}),
    ],
)
def test_a_site_that_is_not_there_is_an_answer_and_no_crash(tool, words):
    # Arrange
    server = FastMCP("test")
    sections.register_tools(server)

    async def call():
        async with Client(server) as client:
            return (await client.call_tool(tool, {**PLACE, **words})).data

    # Act
    said = asyncio.run(call())
    # Assert
    assert said == {"success": False, "error": "the site cannot be reached"}
