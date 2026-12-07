#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/register_figure_claims.py
r"""Register a Clew figure claim for each figrecipe figure Clew knows.

WHY. A PDF reader (scitex-live-paper) frames a figure and opens its evidence
when the bundle carries a figure claim whose ``claim_id`` has an anchor. The
anchors file (``<pdf>-anchors.json``, see ``_figure_anchors.py``) keys each
figure by figrecipe's figure id; registering the claim under that same id
links the printed figure to the run that produced it.

WHAT. For every ``figures`` entry with a source image -- one made with
figrecipe inside a Clew session (the recipe says ``clew_tracked: true``), or
one without a recipe, keyed by its file stem, whose image some run may have
saved (``stx.io.save``, a composed and cropped figure) --
``scitex_clew.add_claim`` registers ``claim_type="figure"``,
``claim_id=<figure id>``, ``source_file=<the source image>``, located at the
figure's ``\label`` in its caption file and stating ``\ref{<label>}``. Clew
resolves the producing session from the image's content hash. When it knows none (the image was not written by a
recorded run, or changed since), the claim is withdrawn again: a figure claim
is only kept when it links to its producing session. A figure id that
already names a claim of another type is left alone (never overwritten or
withdrawn). An image that already has a figure claim under another id (the
author registered it) gets no second claim: that claim's id is written back
as the figure's ``claim_id`` and receives the figure's box in ``anchors``, and
a claim this script registered for the image earlier is withdrawn.
Registered ids are written back into the anchors file as
``figures[<id>].claim_id``.

Skipped, with a notice, when scitex-clew is not installed or the host has no
claim store for the project. Never fatal: the PDF and its anchors are fine
without figure claims.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _claims_store import claims_store_unavailable  # noqa: E402

#: Recorded in each claim's metadata, so the claim says who registered it.
METADATA_SCHEMA = "scitex-writer-figure-claim/v1"


def caption_location(figure: dict, project_root: Path) -> tuple:
    """``(file, line)`` of the figure's ``\\label`` in its caption, else ``(None, None)``."""
    image = figure.get("image")
    label = figure.get("label")
    if not image or not label:
        return None, None
    included = project_root / image
    caption = included.parent.parent / f"{included.stem}.tex"
    if included.parent.name != "jpg_for_compilation" or not caption.is_file():
        return None, None
    pattern = re.compile(r"\\label\{" + re.escape(label) + r"\}")
    for number, line in enumerate(
        caption.read_text(encoding="utf-8", errors="replace").splitlines(), 1
    ):
        if pattern.search(line):
            return caption, number
    return caption, None


def is_candidate(figure: dict) -> bool:
    """Whether a figure may carry a figure claim: it names a source image, and
    a figrecipe figure was saved inside a Clew session (``clew_tracked``)."""
    if not figure.get("source_image"):
        return False
    return bool(figure.get("clew_tracked")) if figure.get("figrecipe") else True


def _file_key(path) -> str | None:
    """The bytes a path names (SHA-256), else None when it is not a file.

    Content, not path: the author's claim may name the linked copy, the run's
    output or a moved checkout of the same image.
    """
    path = Path(path)
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def covering_figure_claims(claims, candidates: dict) -> dict:
    """``{image sha256: claim id}`` of active figure claims registered under an
    id that is not a candidate figure id (an author's own figure claim)."""
    covered = {}
    for claim in claims:
        if claim.claim_type != "figure" or claim.claim_id in candidates:
            continue
        key = _file_key(claim.source_file) if claim.source_file else None
        if key:
            covered.setdefault(key, claim.claim_id)
    return covered


def register(
    anchors_file: Path, project_root: Path, manuscript_tex: Path | None = None
) -> list:
    """Register the figure claims; return ``[(figure_id, outcome), ...]``."""
    payload = json.loads(anchors_file.read_text(encoding="utf-8"))
    figures = payload.get("figures") or {}
    candidates = {fid: fig for fid, fig in figures.items() if is_candidate(fig)}
    if not candidates:
        return []
    if claims_store_unavailable():
        return [
            (fid, "skipped: no claim store for this project on this host")
            for fid in candidates
        ]
    try:
        import scitex_clew as clew
    except ImportError as exc:
        return [
            (fid, f"skipped: scitex-clew is not installed ({exc})")
            for fid in candidates
        ]

    outcomes = []
    active = clew.list_claims(limit=1_000_000)
    taken = {
        c.claim_id: c.claim_type
        for c in active
        if c.claim_id in candidates and c.claim_type != "figure"
    }
    covered = covering_figure_claims(active, candidates)
    own = {
        c.claim_id
        for c in active
        if c.claim_id in candidates
        and c.claim_type == "figure"
        and (getattr(c, "metadata", None) or {}).get("schema") == METADATA_SCHEMA
    }
    anchors = payload.setdefault("anchors", {})
    for fid, fig in candidates.items():
        if fid in taken:
            outcomes.append(
                (fid, f"skipped: claim id already names a {taken[fid]} claim")
            )
            continue
        owner = covered.get(_file_key(project_root / fig["source_image"]))
        if owner:
            # One figure, one claim: the author already registered this image
            # under their own id. A second claim for the same figure would make
            # the Live Paper bundle export refuse both (same figure file).
            # Frame the author's claim instead: give it the figure's box.
            fig["claim_id"] = owner
            if owner not in anchors and fid in anchors:
                anchors[owner] = dict(anchors[fid])
            if fid in own:  # registered by an earlier compile: withdraw it
                clew.remove_claim(fid)
            outcomes.append((fid, f"skipped: figure claim {owner} covers this image"))
            continue
        caption, line = caption_location(fig, project_root)
        where = caption or manuscript_tex
        if where is None:
            outcomes.append(
                (fid, "skipped: no caption or manuscript file to locate it in")
            )
            continue
        try:
            with warnings.catch_warnings():
                warnings.simplefilter(
                    "ignore", RuntimeWarning
                )  # NO_LINEAGE: handled below
                claim = clew.add_claim(
                    str(where),
                    "figure",
                    line_number=line,
                    claim_value=f"\\ref{{{fig['label']}}}"
                    if fig.get("label")
                    else None,
                    source_file=str(project_root / fig["source_image"]),
                    claim_id=fid,
                    metadata={
                        "schema": METADATA_SCHEMA,
                        "figure_id": fid,
                        "recipe": fig.get("recipe"),
                        "image": fig.get("image"),
                    },
                )
            if claim.source_session:
                fig["claim_id"] = fid
                outcomes.append((fid, f"registered (session {claim.source_session})"))
            else:
                clew.remove_claim(fid)
                outcomes.append(
                    (fid, "not registered: Clew knows no run that produced this image")
                )
        except Exception as exc:  # noqa: BLE001 - reported; figure claims are optional
            outcomes.append((fid, f"not registered: {type(exc).__name__}: {exc}"))
    if any(fig.get("claim_id") for fig in figures.values()):
        tmp = anchors_file.with_name(anchors_file.name + ".tmp")
        tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, anchors_file)
    return outcomes


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--anchors", required=True, type=Path, help="<pdf>-anchors.json"
    )
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--manuscript-tex",
        type=Path,
        default=None,
        help="file to locate a figure in when it has no caption file",
    )
    args = parser.parse_args(argv)
    if not args.anchors.is_file():
        print(
            f"WARN:     figure claims: no anchors file at {args.anchors}",
            file=sys.stderr,
        )
        return 0
    for fid, outcome in register(
        args.anchors, args.project_root.resolve(), args.manuscript_tex
    ):
        print(f"INFO:     Figure claim {fid}: {outcome}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# EOF
