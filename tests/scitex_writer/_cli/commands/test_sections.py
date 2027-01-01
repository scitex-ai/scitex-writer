"""``scitex-writer sections``: what is refused before anything is sent."""

import contextlib
import http.server
import json
import socket
import threading

import pytest
from click.testing import CliRunner

pytest.importorskip("pycrdt")
pytest.importorskip("autobahn")

from scitex_writer._cli import main_group  # noqa: E402
from scitex_writer._together._ai import line_of  # noqa: E402
from scitex_writer._utils._proposals import ProposalBook, StaleBase  # noqa: E402
from scitex_writer._utils._workspace_files import WorkspaceFiles  # noqa: E402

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
        (["propose", SITE, PATH, "a", "b"], "--yes"),
        (["propose", "http://site.example/", PATH, "a", "b", "-y"], "on the way"),
    ],
    ids=[
        "open line",
        "no address",
        "nothing",
        "two places",
        "no yes",
        "trial",
        "proposal without yes",
        "proposal over an open line",
    ],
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


def test_a_trial_says_what_would_be_proposed():
    # Arrange
    words = ["propose", SITE, PATH, "old", "new", "--dry-run"]
    # Act
    result = _run(*words)
    # Assert
    assert (result.exit_code, result.output) == (
        0,
        f"Would propose, in {PATH}:\n- old\n+ new\n",
    )


@contextlib.contextmanager
def _site(refusals):
    """A site of this machine that says so many times that the text has moved."""
    asked = []

    class Site(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self._say(200, {"base": f"base-{len(asked)}", "proposals": []})

        def do_POST(self):
            length = int(self.headers["Content-Length"])
            asked.append(json.loads(self.rfile.read(length)))
            if len(asked) <= refusals:
                self._say(409, {"error": str(MOVED)})
            else:
                self._say(201, {"id": "one"})

        def _say(self, status, body):
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def log_message(self, *_words):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/", asked
    server.shutdown()
    server.server_close()


def _moved(tmp_path):
    """What the proposal book itself says when the text has moved."""
    files = WorkspaceFiles(tmp_path)
    files.write_text(PATH, "We rested.\n")
    try:
        ProposalBook(files).propose("older", PATH, "We rested.", "We slept.", "ada")
    except StaleBase as refusal:
        return str(refusal)


MOVED = "Review the proposal against the current manuscript"


def test_the_site_says_it_in_the_words_the_command_waits_for(tmp_path):
    # Arrange
    expected = MOVED
    # Act
    said = _moved(tmp_path)
    # Assert
    assert said == expected


def test_a_proposal_is_sent_again_when_somebody_typed_meanwhile():
    # Arrange
    with _site(refusals=1) as (address, asked):
        # Act
        _run("propose", address, PATH, "old", "new", "--yes")
    # Assert
    assert [sent["base"] for sent in asked] == ["base-0", "base-1"]


def test_a_text_that_never_rests_is_said():
    # Arrange
    with _site(refusals=99) as (address, _asked):
        # Act
        result = _run("propose", address, PATH, "old", "new", "--yes", "--json")
    # Assert
    assert json.loads(result.output) == {"success": False, "error": MOVED}


def test_the_key_is_in_no_word_of_the_command():
    # Arrange
    result = _run("read", "http://127.0.0.1:1/", PATH)
    # Act
    said = result.output
    # Assert
    assert "secret-word" not in said
