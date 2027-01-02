"""Locate paragraph boundaries for first-reference float placement."""

import re
from collections import defaultdict
from pathlib import Path

from _expand_inputs import _outside_project, _project_root
from _printed_text import _LITERAL

_TOKEN = re.compile(
    rf"(?P<literal>{_LITERAL.pattern})"
    r"|\\begin\{(?P<opaque>comment|filecontents\*?)\}.*?\\end\{(?P=opaque)\}"
    r"|%[^\n]*"
    r"|\\newif(?:[ \t\r\n]|%[^\n]*\n)*\\if[A-Za-z@]+"
    r"|\\ref[ \t]*\{(?P<label>(?:fig|tab):[^{}\s]+)\}"
    r"|\\label[ \t]*\{(?P<definition>(?:fig|tab):[^{}\s]+)\}"
    r"|(?P<manual>\\scitex(?:fig|tab))[ \t]*\{(?P<number>[0-9]+)\}"
    r"|\\(?P<environment>begin|end)\{(?P<name_of_environment>[^{}\n]+)\}"
    r"|\\(?P<conditional>if(?!f\b|thenelse\b)[A-Za-z@]*|else|fi)(?![A-Za-z@])"
    r"|\\(?P<paragraph>par)(?![A-Za-z@])"
    r"|\\(?:[A-Za-z@]+|[^\n])"
    r"|(?P<brace>[{}])"
    r"|(?P<blank>^[ \t]*\r?\n)",
    re.MULTILINE | (_LITERAL.flags & re.DOTALL),
)

_BODY = re.compile(
    r"^[ \t]*\\end\{frontmatter\}[^\n]*\n(?P<prose>.*?)"
    r"(?=^[ \t]*(?:\\bibliography[ \t]*\{|\\def\\scitexend(?:tables|figures)\b))",
    re.MULTILINE | re.DOTALL,
)


def _active_labels(base_tex):
    """Read only the placeable files listed by this compilation's end blocks."""
    root = _project_root(base_tex)
    candidates = defaultdict(set)
    for folder, macro in (("figures", "scitexfig"), ("tables", "scitextab")):
        compiled = base_tex.resolve().parent / "contents" / folder / "compiled"
        final = compiled / "FINAL.tex"
        if _outside_project(final, root) or not final.is_file():
            continue
        guard = rf"^\\ifcsname {macro}placed@([0-9]+)\\endcsname"
        for number in re.findall(
            guard, final.read_text(encoding="utf-8"), re.MULTILINE
        ):
            path = compiled / "_placeable" / f"{number}.tex"
            if _outside_project(path, root) or not path.is_file():
                continue
            for token in _TOKEN.finditer(path.read_text(encoding="utf-8")):
                label = token["definition"]
                if label and label.startswith(f"{macro[-3:]}:"):
                    candidates[label].add(f"\\{macro}{{{number}}}")
    return {
        label: next(iter(matches))
        for label, matches in candidates.items()
        if len(matches) == 1
    }


def _paragraph_references(body):
    """Yield offsets after prose paragraphs and their ordinary float references.

    A placement command belongs outside groups, environments and conditionals.
    References inside those constructs do not choose a placement.
    """
    braces = 0
    conditions = 0
    environments = []
    references = []
    for token in _TOKEN.finditer(body):
        if token["environment"] == "begin":
            environments.append(token["name_of_environment"])
        elif token["environment"] == "end":
            if environments and environments[-1] == token["name_of_environment"]:
                environments.pop()
        elif token["brace"] == "{":
            braces += 1
        elif token["brace"] == "}":
            braces = max(0, braces - 1)
        elif token["conditional"] == "fi":
            conditions = max(0, conditions - 1)
        elif token["conditional"] and token["conditional"] != "else":
            conditions += 1
        elif not (braces or conditions or environments):
            if token["label"]:
                references.append(token["label"])
            elif references and (token["blank"] or token["paragraph"]):
                yield token.end(), references
                references = []
    if references and not (braces or conditions or environments):
        yield len(body), references


def _manual_placements(content):
    """Find manual commands outside statically inactive TeX branches."""
    branches: list[bool | None] = []
    for token in _TOKEN.finditer(content):
        conditional = token["conditional"]
        if conditional == "fi":
            if branches:
                branches.pop()
        elif conditional == "else":
            if branches and branches[-1] is not None:
                branches[-1] = not branches[-1]
        elif conditional:
            branches.append({"iftrue": True, "iffalse": False}.get(conditional))
        elif token["manual"] and False not in branches:
            yield f"{token['manual']}{{{token['number']}}}"


def place_referenced_floats(content: str, base_tex: Path) -> str:
    """Insert Writer's existing manual-placement commands into manuscript prose."""
    if base_tex.resolve().parent.name != "01_manuscript":
        return content
    body = _BODY.search(content)
    if body is None:
        return content
    labels = _active_labels(base_tex)
    if not labels:
        return content
    placed = set(_manual_placements(content))
    pieces = []
    start = 0
    for end, references in _paragraph_references(body["prose"]):
        commands = []
        for label in references:
            if (command := labels.get(label)) and command not in placed:
                commands.append(command)
                placed.add(command)
        if commands:
            pieces.extend(
                (body["prose"][start:end], "\n\n", "\n".join(commands), "\n\n")
            )
            start = end
    if not pieces:
        return content
    pieces.append(body["prose"][start:])
    return (
        content[: body.start("prose")] + "".join(pieces) + content[body.end("prose") :]
    )
