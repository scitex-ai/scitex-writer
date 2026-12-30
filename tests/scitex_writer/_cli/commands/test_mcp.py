"""Smoke test: `scitex_writer._cli.commands.mcp` imports cleanly."""

import importlib
import json

from click.testing import CliRunner

from scitex_writer._cli.commands.mcp import mcp_group


def test_module_exposes_mcp_group():
    # Arrange
    # Act
    module = importlib.import_module("scitex_writer._cli.commands.mcp")
    # Assert
    assert hasattr(module, "mcp_group")


def test_mcp_group_has_expected_subcommands():
    # Arrange
    from scitex_writer._cli.commands.mcp import mcp_group

    # Act
    names = set(mcp_group.commands.keys())
    # Assert
    assert {"install", "list-tools", "doctor", "start"} <= names


def test_install_json_contains_a_server_command():
    # Arrange
    runner = CliRunner()

    # Act
    result = runner.invoke(mcp_group, ["install", "--json"])

    # Assert
    assert json.loads(result.output)["mcpServers"]["scitex-writer"]["args"][-2:] == [
        "mcp",
        "start",
    ]


def test_doctor_json_contains_a_server_check():
    # Arrange
    runner = CliRunner()

    # Act
    result = runner.invoke(mcp_group, ["doctor", "--json"])
    checks = json.loads(result.output)["checks"]

    # Assert
    assert {entry["name"] for entry in checks} == {"fastmcp", "MCP server", "CLI"}
