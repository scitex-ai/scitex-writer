"""How long a section is, as the page counts it (``text-length.ts``)."""

from __future__ import annotations

import re

_COMMENT = re.compile(r"(?<!\\)%.*$", re.MULTILINE)
_COMMAND = re.compile(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?(\{[^}]*\})?")


def length_of(text: str) -> dict:
    """``{"words": n, "characters": n}`` without comments, commands and spaces."""
    text = _COMMENT.sub("", text)
    words = re.sub(r"[{}]", " ", _COMMAND.sub(" ", text)).split()
    characters = re.sub(r"[{}\\\s]", "", _COMMAND.sub("", text))
    return {"words": len(words), "characters": len(characters)}
