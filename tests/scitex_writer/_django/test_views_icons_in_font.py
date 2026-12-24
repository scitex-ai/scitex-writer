"""Every icon of the editor is in the icon font its page loads."""

import re
from pathlib import Path

import scitex_sdk

import scitex_writer._django as editor

DJANGO = Path(editor.__file__).parent
FONT = (
    Path(scitex_sdk.__file__).parent
    / "ui/static/scitex_sdk/ui/vendor/font-awesome/css/all.min.css"
)


def test_no_icon_is_missing_in_the_font():
    # Arrange
    font = set(re.findall(r"\.(fa-[a-z0-9-]+)", FONT.read_text(encoding="utf-8")))
    sources = [
        *DJANGO.glob("templates/**/*.html"),
        *DJANGO.glob("frontend/src/*.ts"),
    ]
    # Act
    used = {
        icon
        for source in sources
        for icon in re.findall(r"\bfa-[a-z0-9-]+", source.read_text(encoding="utf-8"))
    }
    # Assert
    assert (len(used) > 20, used - font) == (True, set())
