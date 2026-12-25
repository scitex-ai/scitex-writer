#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/skills/test_skill_pages_match_code.py

r"""What the skill pages say is checked against the code.

* The grep gate of ``26_writing-during-exploration.md`` is run as printed: it
  must find a planted placeholder and a planted unresolved claim. For months it
  asked for two backslashes, so every manuscript looked clean.
* Every ``writer_*`` tool a page names is registered on the MCP server.
"""

import asyncio
import re
import shutil
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_PAGES = _ROOT / "src" / "scitex_writer" / "_skills" / "scitex-writer"
_BASH = shutil.which("bash") or "/bin/bash"


def _gate_step(number: int) -> str:
    """The commands of one numbered step of the page's grep gate."""
    page = (_PAGES / "26_writing-during-exploration.md").read_text(encoding="utf-8")
    block = page.split("## Pre-submission grep gate")[1].split("```bash\n")[1]
    block = block.split("```")[0]
    return re.split(r"^# \d\. ", block, flags=re.MULTILINE)[number]


@pytest.fixture
def paper(tmp_path):
    """A project whose files hold no placeholder, only their definitions."""
    contents = tmp_path / "paper" / "01_manuscript" / "contents"
    (contents / "figures" / "caption_and_media").mkdir(parents=True)
    (contents / "latex_styles").mkdir()
    (contents / "latex_styles" / "formatting.tex").write_text(
        "\\newcommand{\\ph}[1]{\\placeholder{#1}}\n", encoding="utf-8"
    )
    (contents / "results.tex").write_text(
        "% \\placeholder{old note}\nText.\n", encoding="utf-8"
    )
    return tmp_path


def _run_gate(paper: Path, step: int) -> str:
    lines = _gate_step(step).split("\n", 1)[1]
    return subprocess.run(
        [_BASH, "-c", lines], cwd=paper, capture_output=True, text=True
    ).stdout


@pytest.mark.parametrize("step", [2, 3])
def test_source_gate_is_silent_on_a_finished_manuscript(paper, step):
    # Arrange
    expected = ""
    # Act
    found = _run_gate(paper, step)
    # Assert
    assert found == expected


@pytest.mark.parametrize(
    "step,file,planted",
    [
        (2, "results.tex", r"\placeholder{the result}"),
        (2, "results.tex", r"We tested \ph{N} mice. %% todo"),
        (2, "results.tex", r"\hl{[PLACEHOLDER: effect]}"),
        (2, "figures/caption_and_media/01_fig.tex", r"\caption{\ph{legend}}"),
        (3, "results.tex", r"as shown before \hlref{XXX}"),
    ],
)
def test_source_gate_finds_a_planted_placeholder(paper, step, file, planted):
    # Arrange
    target = paper / "paper" / "01_manuscript" / "contents" / file
    target.write_text(planted + "\n", encoding="utf-8")
    # Act
    found = _run_gate(paper, step)
    # Assert
    assert planted in found


@pytest.mark.parametrize(
    "claim_id", ["simple_id", "bm198_overhead_ranges", "Group-A", "cohort 2 mean"]
)
def test_pdf_gate_finds_an_unresolved_claim(claim_id):
    # Arrange: the page pipes the text of the PDF into this filter.
    grep = _gate_step(1).split("\n  | ", 1)[1].split("\n", 1)[0]
    text = f"The value was [claim:{claim_id}] in all."
    # Act
    found = subprocess.run(
        [_BASH, "-c", grep], input=text, capture_output=True, text=True
    ).stdout
    # Assert
    assert found.strip() == f"[claim:{claim_id}"


@pytest.fixture
def registered_tools():
    """The names of the tools the MCP server registers."""
    fastmcp = pytest.importorskip("fastmcp")
    from scitex_writer._mcp.tools import register_all_tools

    server = fastmcp.FastMCP("names")
    register_all_tools(server)
    return {tool.name for tool in asyncio.run(server.list_tools())}


@pytest.mark.parametrize(
    "path",
    [_PAGES / "05_mcp-tools.md", _ROOT / "docs" / "MCP_TOOLS.md"],
    ids=lambda path: path.name,
)
def test_page_names_only_registered_tools(registered_tools, path):
    # Arrange
    named = set(re.findall(r"`(writer_\w+)`", path.read_text(encoding="utf-8")))
    # Act
    unknown = named - registered_tools
    # Assert
    assert unknown == set()


def test_tool_reference_lists_every_registered_tool(registered_tools):
    # Arrange
    page = (_ROOT / "docs" / "MCP_TOOLS.md").read_text(encoding="utf-8")
    # Act
    missing = {name for name in registered_tools if f"`{name}`" not in page}
    # Assert
    assert missing == set()


# EOF
