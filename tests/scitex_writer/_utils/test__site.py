"""Where the key of an account goes, and where it does not."""

import contextlib
import http.server
import threading

import pytest

from scitex_writer._utils._site import NotAsked, api_address, ask

SITE = "https://site.example/apps/writer/?project=ada/sleep"


@pytest.mark.parametrize(
    "page, reason",
    [
        ("http://site.example/", "the key would be readable on the way"),
        ("site.example", "must begin with https://"),
        ("file:///etc/passwd", "must begin with https://"),
    ],
)
def test_the_key_goes_over_no_open_line(page, reason):
    # Arrange
    asked = page
    # Act
    # Assert
    with pytest.raises(NotAsked, match=reason):
        api_address(asked, "comments", with_key=True)


def test_the_address_belongs_to_the_page():
    # Arrange
    page = SITE + "&section=x#top"
    # Act
    address = api_address(page, "comments")
    # Assert
    assert address == "https://site.example/apps/writer/api/comments?project=ada%2Fsleep"


@pytest.fixture
def elsewhere():
    """A site that sends everybody on to another place, which writes down the keys."""
    keys = []

    class Place(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/other"):
                keys.append(self.headers.get("Authorization"))
            self.send_response(302)
            self.send_header("Location", "/other")
            self.end_headers()

        def log_message(self, *_words):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Place)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/", keys
    server.shutdown()
    server.server_close()


def test_the_key_does_not_follow_to_another_address(elsewhere):
    # Arrange
    page, keys = elsewhere
    # Act
    with contextlib.suppress(NotAsked):
        ask(page, "comments", "secret-word")
    # Assert
    assert keys == []
