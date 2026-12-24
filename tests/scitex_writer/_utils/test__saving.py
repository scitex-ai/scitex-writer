"""Bibliography, tables, figures and the MCP tools: nothing is lost silently."""

from __future__ import annotations

import asyncio
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from scitex_writer import bib, figures, tables
from scitex_writer._dataclasses.core._DocumentSection import DocumentSection
from scitex_writer._mcp.handlers import _citation_style
from scitex_writer._utils._workspace_files import WorkspaceFiles

BIB = "00_shared/bib_files"
TABLES = "01_manuscript/contents/tables/caption_and_media"
FIGURES = "01_manuscript/contents/figures/caption_and_media"


@pytest.fixture
def project(tmp_path):
    root = tmp_path.resolve() / "project"
    for folder in (BIB, TABLES, FIGURES, "00_shared/latex_styles"):
        (root / folder).mkdir(parents=True)
    return root


@pytest.fixture
def picture(tmp_path):
    path = tmp_path / "plot.png"
    path.write_bytes(b"first picture")
    return path


def entry(key, title="A title"):
    return f"@article{{{key},\n  title = {{{title}}},\n}}"


def at_once(function, items):
    with ThreadPoolExecutor(len(items)) as pool:
        return list(pool.map(function, items))


def mcp_tool(name):
    fastmcp = pytest.importorskip("fastmcp")
    from scitex_writer._mcp.tools import bib as bib_tools
    from scitex_writer._mcp.tools import figures as figure_tools
    from scitex_writer._mcp.tools import tables as table_tools

    server = fastmcp.FastMCP("test")
    for module in (bib_tools, figure_tools, table_tools):
        module.register_tools(server)
    return asyncio.run(server.get_tool(name)).fn


# ---- the bibliography


def test_every_entry_that_was_accepted_is_in_the_file(project):
    # Arrange
    keys = [f"Key{number}" for number in range(16)]
    # Act
    answers = at_once(lambda key: bib.add(str(project), entry(key)), keys)
    # Assert
    accepted = {a["citation_key"] for a in answers if a["success"]}
    stored = (project / BIB / "custom.bib").read_text()
    assert accepted and accepted == set(re.findall(r"@article\{(\w+)", stored))


def test_one_key_added_at_once_is_added_once(project):
    # Arrange
    files = [f"{number}.bib" for number in range(8)]
    # Act
    answers = at_once(lambda name: bib.add(str(project), entry("Same"), name), files)
    # Assert
    assert sum(answer["success"] for answer in answers) == 1


def test_an_entry_added_while_another_is_removed_stays(project):
    # Arrange
    bib.add(str(project), entry("Old"))
    actions = [lambda: bib.remove(str(project), "Old")] + [
        lambda key=key: bib.add(str(project), entry(key)) for key in ("A", "B", "C")
    ]
    # Act
    answers = at_once(lambda action: action(), actions)
    # Assert
    kept = {a["citation_key"] for a in answers[1:] if a["success"]}
    listed = bib.list_entries(str(project), "custom.bib")["entries"]
    assert kept <= {row["citation_key"] for row in listed}


def test_an_entry_that_is_only_in_the_merged_file_stays(project):
    # Arrange
    (project / BIB / "bibliography.bib").write_text(entry("FromTheEditor"))
    bib.add(str(project), entry("Other"))
    # Act
    bib.merge(str(project))
    # Assert
    assert "FromTheEditor" in (project / BIB / "bibliography.bib").read_text()


def test_merging_keeps_an_entry_with_an_at_sign_whole(project):
    # Arrange
    bib.add(str(project), entry("Mail", "write to me@example.org today"))
    # Act
    bib.merge(str(project))
    # Assert
    merged = (project / BIB / "bibliography.bib").read_text()
    assert "me@example.org today" in merged


def test_a_key_with_a_plus_sign_is_found(project):
    # Arrange
    bib.add(str(project), entry("Smith+2024"))
    # Act
    found = bib.get(str(project), "Smith+2024")
    # Assert
    assert found["success"]


def test_the_mcp_tool_adds_an_entry(project):
    # Arrange
    add = mcp_tool("writer_bib_add")
    # Act
    answer = add(str(project), entry("Smith2024"))
    # Assert
    assert answer["success"]


def test_the_mcp_tool_refuses_a_key_that_is_there(project):
    # Arrange
    add = mcp_tool("writer_bib_add")
    add(str(project), entry("Smith2024"))
    # Act
    answer = add(str(project), entry("Smith2024"), "other.bib")
    # Assert
    assert answer["error"] == "Duplicate citation key: Smith2024"


# ---- tables


def test_a_table_changed_meanwhile_is_not_replaced(project):
    # Arrange
    version = tables.add(str(project), "01_t", "a\n1", "First")["version"]
    (project / TABLES / "01_t.tex").write_text("\\caption{By hand}")
    # Act
    answer = tables.add(str(project), "01_t", "a\n2", "Second", version=version)
    # Assert
    assert (answer.get("code"), (project / TABLES / "01_t.csv").read_text()) == (
        "file_changed",
        "a\n1",
    )


def test_a_table_is_replaced_on_its_listed_version(project):
    # Arrange
    tables.add(str(project), "01_t", "a\n1", "First")
    version = tables.list(str(project))["tables"][0]["version"]
    # Act
    tables.add(str(project), "01_t", "a\n2", "Second", version=version)
    # Assert
    assert (project / TABLES / "01_t.csv").read_text() == "a\n2"


def test_a_taken_table_name_can_be_refused(project):
    # Arrange
    tables.add(str(project), "01_t", "a\n1", "First")
    # Act
    answer = mcp_tool("writer_tables_add")(
        str(project), "01_t", "a\n2", "Second", version="none"
    )
    # Assert
    assert answer["success"] is False


def test_replacing_a_table_without_a_version_is_said(project):
    # Arrange
    tables.add(str(project), "01_t", "a\n1", "First")
    # Act
    answer = tables.add(str(project), "01_t", "a\n2", "Second")
    # Assert
    assert answer["replaced"] is True


# ---- figures


def test_a_figure_changed_meanwhile_is_not_replaced(project, picture):
    # Arrange
    version = figures.add(str(project), "01_f", str(picture), "First")["version"]
    (project / FIGURES / "01_f.tex").write_text("\\caption{By hand}")
    # Act
    figures.add(str(project), "01_f", str(picture), "Second", version=version)
    # Assert
    assert (project / FIGURES / "01_f.tex").read_text() == "\\caption{By hand}"


def test_a_figure_over_a_link_leaves_the_linked_file(project, picture, tmp_path):
    # Arrange
    original = tmp_path / "original.png"
    original.write_bytes(b"original")
    (project / FIGURES / "01_f.png").symlink_to(original)
    # Act
    mcp_tool("writer_figures_add")(str(project), "01_f", str(picture), "Caption")
    # Assert
    assert original.read_bytes() == b"original"


# ---- other writers


def test_a_section_object_does_not_write_on_an_old_version(tmp_path):
    # Arrange
    path = tmp_path / "abstract.tex"
    path.write_text("first")
    section = DocumentSection(path)
    version = section.version()
    path.write_text("somebody else's")
    # Act
    section.write("mine", version=version)
    # Assert
    assert path.read_text() == "somebody else's"


def test_the_citation_style_is_still_set(project):
    # Arrange
    style = project / _citation_style.BIB_REL
    style.write_text("\\bibliographystyle{plain}\n")
    # Act
    _citation_style.apply(str(project), "manuscript", "ieee")
    # Assert
    assert "\n\\bibliographystyle{ieee}\n" in style.read_text()


def test_without_a_folder_lock_the_version_is_still_compared(tmp_path):
    # Arrange
    path = Path(tmp_path.resolve() / "abstract.tex")
    path.write_text("somebody else's")
    files = WorkspaceFiles(tmp_path)
    # Act
    files._change_without_lock("abstract.tex", lambda old: old + b" text", None)
    # Assert
    assert path.read_text() == "somebody else's text"
