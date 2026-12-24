#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_printed_claims.py
# Purpose: The badge speaks of the claims a reader can see in this document.

r"""Count the claims this document prints, not those the project registered.

Clew's counts (``\clew@total`` and the others) are over every claim of the
project. In a PDF "Clew Verified" or "5 claims, 1 unverified" must be about the
claims on its pages. So the counts are made again from the marks in the text
and the status Clew gave each claim (``\clew@status@<id>``).

A claim without a status, or a mark whose claim cannot be read from the source
(an id put together while typesetting), counts as a claim that is not verified.
"""

import re

from _unwritten_rule import load

#: Marks that print a claim, by the number of their arguments.
_ID_MARKS = {"vclaim": 1, "clewval": 1, "clewmark": 2, "clewsentence": 2, "sclaim": 3}
#: Marks that print nothing of their own when Clew does not know the id.
_IF_KNOWN = ("clewfig", "clewcite")
_MARK = re.compile(rf"\\({'|'.join([*_ID_MARKS, *_IF_KNOWN])})(?![A-Za-z@])")

_STATUS = re.compile(r"\\@namedef\{clew@status@([A-Za-z0-9]+)\}\{([^{}]*)\}")
_COUNT = r"\\def\\clew@{}\{{\d+\}}"
_DEFINITION = re.compile(
    r"\\(?:(?:re)?newcommand|providecommand|DeclareRobustCommand"
    r"|(?:New|Renew|Provide|Declare)(?:Expandable)?DocumentCommand|[gex]?def)"
    r"\*?\s*(?:\{\s*\\([A-Za-z@]+)\s*\}|\\([A-Za-z@]+))"
)
_NOT_PRINTED = re.compile(
    r"\\iffalse(?![A-Za-z]).*?\\fi(?![A-Za-z])"
    r"|\\begin\{(comment|verbatim\*?|lstlisting)\}.*?\\end\{\1\}"
    r"|\\verb\*?([^A-Za-z*\s]).*?\2"
    r"|\\end\{document\}.*",
    re.S,
)
_FLOAT = re.compile(r"\\begin\{((?:figure|table)\*?)\}.*?\\end\{\1\}", re.S)
_GRAPHIC = re.compile(r"\\includegraphics\*?\s*(?:\[[^][]*\])?\s*\{([^{}]+)\}")
_LABEL = re.compile(r"\\label\s*(?:\[[^][]*\])?\s*\{([^{}]+)\}")
_ROUNDS = 8


def _key(claim_id):
    """The name Clew and the style give the id."""
    return re.sub(r"[^a-zA-Z0-9]", "", claim_id)


def _argument(text, at, pair="{}"):
    """``(content, end)`` of the group that starts at or after ``at``."""
    while at < len(text) and text[at].isspace():
        at += 1
    if text[at : at + 1] != pair[0]:
        return None, at
    depth = 0
    for i in range(at, len(text)):
        if text[i] in pair and text[i - 1] != "\\":
            depth += 1 if text[i] == pair[0] else -1
            if not depth:
                return text[at + 1 : i], i + 1
    return None, at


def _definitions(text):
    """``([(name, meaning, default)], text without them)``."""
    found, rest, last = [], [], 0
    for match in _DEFINITION.finditer(text):
        if match.start() < last:
            continue
        at, default = match.end(), None
        if "DocumentCommand" in match[0]:
            _, at = _argument(text, at)
        elif match[0].endswith("}") or "command" in match[0].lower():
            number, at = _argument(text, at, "[]")
            if number is not None:
                default, at = _argument(text, at, "[]")
        else:
            at += len(re.match(r"[^{}\n]*", text[at:])[0])
        meaning, end = _argument(text, at)
        if meaning is None:
            continue
        found.append((match[1] or match[2], meaning, default))
        rest.append(text[last : match.start()])
        last = end
    return found, "".join(rest) + text[last:]


def _expand(text, macros):
    """``text`` with the author's own macros that hold a mark written out."""
    if not macros:
        return text
    names = "|".join(map(re.escape, macros))
    call = re.compile(rf"\\({names})(?![A-Za-z@])")
    for _ in range(_ROUNDS):
        pieces, last = [], 0
        for match in call.finditer(text):
            if match.start() < last:
                continue
            meaning, default = macros[match[1]]
            at = match.end()
            values = []
            if default is not None:
                given, at = _argument(text, at, "[]")
                values.append(default if given is None else given)
            wanted = max(map(int, re.findall(r"#([1-9])", meaning)), default=0)
            while len(values) < wanted:
                value, at = _argument(text, at)
                if value is None:
                    break
                values.append(value)
            for number, value in enumerate(values, 1):
                meaning = meaning.replace(f"#{number}", value)
            pieces += [text[last : match.start()], meaning]
            last = at
        if not pieces:
            break
        text = "".join(pieces) + text[last:]
    return text


def _figure_claims(text, known):
    """Claims whose figure has the coloured bar: by its label, else its file."""
    printed = set()

    def add(part):
        files = _GRAPHIC.findall(part)
        labels = {_key(label) for label in _LABEL.findall(part)} & known
        names = {_key(f.rsplit("/", 1)[-1].split(".")[0]) for f in files} & known
        if files:
            printed.update(labels or names)
        return ""

    rest = _FLOAT.sub(lambda m: add(m[0]), text)
    for name in _GRAPHIC.findall(rest):
        add(rf"\includegraphics{{{name}}}")
    return printed


def printed_claims(content, runtime, known):
    """``(ids, number of marks whose id cannot be read)`` of a document."""
    rule = load()
    text = rule.mask_comments(content)
    begin = rule._body_start(text)
    before, _ = _definitions(text[:begin])
    inside, body = _definitions(_NOT_PRINTED.sub(" ", text[begin:]))
    late, more = _definitions(_NOT_PRINTED.sub(" ", rule.mask_comments(runtime)))
    marks = {*_ID_MARKS, *_IF_KNOWN}
    macros, size = {}, -1
    while size != len(macros):
        size = len(macros)
        holds = re.compile(
            rf"\\(?:{'|'.join(map(re.escape, [*marks, *macros]))})(?![A-Za-z@])"
        )
        for name, meaning, default in before + inside + late:
            if name not in marks and "@" not in name and holds.search(meaning):
                macros[name] = (meaning, default)
    body = _expand(f"{body}\n{more}", macros)

    ids, unreadable = set(), 0
    for match in _MARK.finditer(body):
        at = match.end()
        if match[1] == "vclaim":
            _, at = _argument(body, at, "[]")
        claim_id, _ = _argument(body, at)
        readable = claim_id is not None and not re.search(r"[\\#{}]", claim_id)
        key = _key(claim_id) if readable else ""
        if match[1] in _IF_KNOWN:
            # Clew counts citations in a line of their own.
            counted = match[1] == "clewfig" or r"\def\clew@citations{" not in text
            ids |= {key} & known if counted else set()
        elif key:
            ids.add(key)
        else:
            unreadable += 1
    if re.search(r"(?m)^[ \t]*\\clewpresmarkerstrue(?![A-Za-z])", text):
        ids |= _figure_claims(body, known)
    return ids, unreadable


def count_printed_claims(content, runtime=""):
    r"""``content`` with Clew's counts over the claims it prints.

    ``runtime`` is text the document reads while it is typeset.
    """
    if not re.search(_COUNT.format("total"), content):
        return content
    status = dict(_STATUS.findall(load().mask_comments(content)))
    ids, unreadable = printed_claims(content, runtime, set(status))
    given = [status.get(claim_id) for claim_id in ids]
    total = len(ids) + unreadable
    verified, exceptions = given.count("verified"), given.count("exception")
    counts = {
        "verified": verified,
        "exceptions": exceptions,
        "allverified": int(total > 0 and verified == total),
    }
    first = f"\\def\\clew@total{{{total}}}"
    for name, number in counts.items():
        line = f"\\def\\clew@{name}{{{number}}}"
        content, found = re.subn(_COUNT.format(name), lambda _: line, content)
        if not found:
            first += line
    return re.sub(_COUNT.format("total"), lambda _: first, content)


# EOF
