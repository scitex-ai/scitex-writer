#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: scripts/maintenance/collect_template_texts.py

"""Write ``_compile/template_texts.json``: every sample text a template shipped.

The compile leaves a section out of the PDF while it still equals one of these
texts (``src/scitex_writer/_compile/_unwritten.py``). They are read from

* this repository's template files, as they are now and as they were in every
  commit since the template holds sample text (:data:`SINCE`); and
* the same files of other templates, given as folders (scitex-template's
  ``templates/minimal/scitex/writer``).

The letter to the reviewers is not a paper: its sample texts are left alone.

Texts already in the file stay in it: a project made with an old template must
be recognised for ever. Run it after changing a sample text; a test fails until
then::

    python scripts/maintenance/collect_template_texts.py [<template folder> ...]
"""

import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "python"))

from _unwritten_rule import load  # noqa: E402

rule = load()

#: Earlier commits hold a real paper in the place of the sample text.
SINCE = "2025-10-29"
#: Text of that paper which stayed a while longer: never a sample.
NOT_A_SAMPLE = re.compile(r"neurovista|ieeg", re.IGNORECASE)

MEDIA = "contents/{}/caption_and_media"
DOCUMENTS = {
    "01_manuscript": (
        "abstract introduction methods results discussion additional_info "
        "data_availability highlights graphical_abstract keywords"
    ).split(),
    "02_supplementary": ["methods", "results", "keywords"],
}
SECTIONS = ["00_shared/keywords.tex"] + [
    f"{folder}/contents/{name}.tex"
    for folder, names in DOCUMENTS.items()
    for name in names
]
CAPTIONS = [
    f"01_manuscript/{MEDIA.format('figures')}/01_example_figure.tex",
    f"01_manuscript/{MEDIA.format('figures')}/02_another_example.tex",
    f"01_manuscript/{MEDIA.format('tables')}/01_example_table.tex",
    *(
        f"02_supplementary/{MEDIA.format(f'{kind}s')}/{number}_example_"
        f"supplementary_{kind}.tex"
        for kind in ("figure", "table")
        for number in ("01", "S1")
    ),
]

#: Headings of the template that mean nothing without a text below them.
TITLES = [
    "Introduction",
    "Methods",
    "Results",
    "Discussion",
    "Abstract",
    "Keywords",
    "Highlights",
    "Graphical Abstract",
    "Data Availability Statement",
    "Ethics Declarations",
    "Author Contributions",
    "Acknowledgments",
    "Declaration of Interests",
    "Inclusion and Diversity Statement",
    "Declaration of Generative AI in Scientific Writing",
    "Supplementary Methods",
    "Supplementary Results",
    "Tables",
    "Figures",
]


def git(*args):
    done = subprocess.run(
        ["git", "-C", str(REPO), *args], capture_output=True, text=True, check=False
    )
    return done.stdout if done.returncode == 0 else ""


def versions(path):
    """The texts ``path`` had since :data:`SINCE`, the oldest first."""
    before = git("rev-list", "-1", f"--before={SINCE}", "HEAD").split()
    commits = git("rev-list", "--reverse", f"--since={SINCE}", "HEAD", "--", path)
    for commit in before + commits.split():
        yield git("show", f"{commit}:{path}")
    current = REPO / path
    yield current.read_text(encoding="utf-8") if current.is_file() else ""


def initialized_texts():
    """What ``initialize_contents.sh`` writes: the heredocs of the script."""
    script = (REPO / "scripts/shell/initialize_contents.sh").read_text("utf-8")
    script = script.partition("init_revision()")[0]
    here = re.compile(r'cat >"([^"]+)" <<\'(LATEX|CSV)\'\n(.*?)\n\2\n', re.DOTALL)
    for path, _, text in here.findall(script):
        yield path, text


def collect(templates):
    """``{fingerprint: how the text begins}`` of all sample texts."""
    texts = dict(rule.known_texts()["texts"]) if rule.TEMPLATE_TEXTS.exists() else {}

    def add(title, text):
        if rule.words(text) and not NOT_A_SAMPLE.search(text):
            begins = f"{title}: {rule.words(text)}"[:72]
            texts.setdefault(rule.fingerprint(title, text), begins)

    def add_file(path, text):
        if re.search(r"/\w\d_\w*example\w*\.(?:tex|csv)$", path):
            add("csv" if path.endswith(".csv") else "caption", text)
            return
        for title, body in rule.sample_pieces(text):
            add(title, body)

    for path in SECTIONS + CAPTIONS:
        for text in versions(path):
            add_file(path, text)
        for template in templates:
            file = Path(template) / path
            if file.is_file():
                add_file(path, file.read_text(encoding="utf-8"))
    for path, text in initialized_texts():
        add_file(path, text)
    # The template's own highlights, with the comment signs taken away.
    for count in (3, 4):
        items = " ".join(rf"\item Highlight \#{n + 1}" for n in range(count))
        add("Highlights", items)
    return texts


if __name__ == "__main__":
    known = {"titles": TITLES, "texts": dict(sorted(collect(sys.argv[1:]).items()))}
    rule.TEMPLATE_TEXTS.write_text(
        json.dumps(known, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    sys.stdout.write(f"{len(known['texts'])} texts in {rule.TEMPLATE_TEXTS}\n")

# EOF
