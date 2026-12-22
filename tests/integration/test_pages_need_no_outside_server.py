"""Writer's pages load nothing from another server before the editor starts."""

import re
from pathlib import Path

import scitex_writer

TEMPLATES = Path(scitex_writer.__file__).parent / "_django" / "templates"
_OUTSIDE = re.compile(
    r"<(?:link|script)\b[^>]*(?:href|src)=[\"'](?:https?:)?//[^>]*>", re.S
)
_COMMENTS = re.compile(
    r"<!--.*?-->|\{#.*?#\}|\{% comment %\}.*?\{% endcomment %\}", re.S
)


def test_no_page_loads_from_another_server():
    # Arrange
    pages = sorted(TEMPLATES.rglob("*.html"))
    # Act
    outside = {
        page.name: found
        for page in pages
        if (found := _OUTSIDE.findall(_COMMENTS.sub("", page.read_text("utf-8"))))
    }
    # Assert
    assert (bool(pages), outside) == (True, {})
