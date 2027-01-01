"""``scitex-writer sections``: what is refused before anything is sent."""

import json
import socket

import pytest
from click.testing import CliRunner

pytest.importorskip("pycrdt")
pytest.importorskip("autobahn")

from scitex_writer._cli import main_group  # noqa: E402
from scitex_writer._together._ai import line_of  # noqa: E402

PATH = "01_manuscript/contents/methods.tex"
SITE = "https://site.example/apps/writer/?project=ada/sleep"


def _run(*words, key="secret-word"):
    return CliRunner(env={"SCITEX_WRITER_KEY": key}).invoke(
        main_group, ["sections", *words]
    )


@pytest.mark.parametrize(
    "page, line",
    [
        (
            SITE,
            "wss://site.example/apps/writer/api/together?project=ada%2Fsleep&path=a.tex&writer_wire=2",
        ),
        (
            SITE + "&section=x#top",
            "wss://site.example/apps/writer/api/together?project=ada%2Fsleep&path=a.tex&writer_wire=2",
        ),
        (
            "http://127.0.0.1:8000/",
            "ws://127.0.0.1:8000/api/together?path=a.tex&writer_wire=2",
        ),
        (
            "https://me:word@site.example/",
            "wss://site.example/api/together?path=a.tex&writer_wire=2",
        ),
    ],
    ids=["site", "address of a section", "own machine", "with a password"],
)
def test_the_line_belongs_to_the_page(page, line):
    # Arrange
    path = "a.tex"
    # Act
    found = line_of(page, path)
    # Assert
    assert found == line


@pytest.mark.parametrize(
    "words, reason",
    [
        (
            ["read", "http://site.example/", PATH],
            "the key would be readable on the way",
        ),
        (["read", "site.example", PATH], "must begin with https://"),
        (["write", SITE, PATH, "", "--yes"], "There is nothing to write"),
        (
            ["write", SITE, PATH, "a", "-y", "--after", "b", "--instead-of", "c"],
            "not both",
        ),
        (["write", SITE, PATH, "a"], "--yes"),
        (["write", "http://site.example/", PATH, "a", "--dry-run"], "on the way"),
    ],
    ids=["open line", "no address", "nothing", "two places", "no yes", "trial"],
)
def test_it_says_why_nothing_is_done(words, reason):
    # Arrange
    run = _run
    # Act
    result = run(*words)
    # Assert
    assert result.exit_code != 0 and reason in result.output


def test_a_site_that_does_not_answer_is_said_as_json():
    # Arrange
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        address = f"http://127.0.0.1:{taken.getsockname()[1]}/"
        # Act
        result = _run("read", address, PATH, "--json")
    # Assert
    assert json.loads(result.output) == {
        "success": False,
        "error": "the site cannot be reached",
    }


def test_the_key_is_in_no_word_of_the_command():
    # Arrange
    result = _run("read", "http://127.0.0.1:1/", PATH)
    # Act
    said = result.output
    # Assert
    assert "secret-word" not in said
