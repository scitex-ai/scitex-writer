#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_verification_box.py
# Purpose: No verification box in a document that marks nothing.

r"""The box, badge and closing line of Clew belong to a document with marks.

Clew's store counts what the PROJECT registered, and that can be more than
nothing while this document cites none of it. The box "Provenance marks ...
Clew Verified" then stands above a text without one mark. So these toggles are
turned off, in place, in a document that uses no mark. What the author put into
the text by hand (``\clewVerifiedBadge``, ``\clewIntro``) stays, and so do the
bars beside figures that are claims.
"""

import re

from _unwritten_rule import load

#: What marks something in the text, and the box placed by hand.
MARKS = (
    "vclaim clewval clewmark clewcite clewfig clewsentence sclaim clewverified "
    "clewIntro"
).split()

_AUTOMATIC = re.compile(
    r"(?m)^([ \t]*\\clewpres(?:intro|badge|attest|legendfirst))true(?![A-Za-z])"
)


def drop_box_without_marks(content, runtime=""):
    """``content`` with Clew's automatic box off when nothing is marked.

    ``runtime`` is text the document reads while it is typeset.
    """
    if load().uses_macro(content, MARKS, runtime):
        return content
    return _AUTOMATIC.sub(r"\1false", content)


# EOF
