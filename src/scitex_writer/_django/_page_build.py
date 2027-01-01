"""Which build of the page this server has, and which form its answers have.

A page that is open for days compares it with the build it was loaded from.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

#: It names the main part of the page, whose name changes with its text.
ENTRY = Path(__file__).parent / "static/writer/assets/index.js"

#: One more when an open page could not work with the answers of this server any more:
#: a field or an address it uses has another name, another meaning, or is gone.
ANSWERS = 1


def name_of_build(entry: Path = ENTRY, answers: int = ANSWERS) -> str:
    """Empty when the page is not built here. A few hundred letters are read."""
    try:
        text = entry.read_bytes() + f"\nanswers {answers}".encode()
        return hashlib.sha256(text).hexdigest()[:16]
    except OSError:
        return ""


# EOF
