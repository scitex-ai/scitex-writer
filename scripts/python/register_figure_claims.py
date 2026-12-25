#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/register_figure_claims.py
r"""Register a Clew figure claim for each figrecipe figure Clew knows.

WHY. A PDF reader (scitex-live-paper) frames a figure and opens its evidence
when the bundle carries a figure claim whose ``claim_id`` has an anchor. The
anchors file (``<pdf>-anchors.json``, see ``_figure_anchors.py``) keys each
figure by its figure id; the claim's id is written back as
``figures[<figure id>].claim_id`` and the figure's box is copied to
``anchors[<claim id>]``, which links the printed figure to the run that
produced it.

THE CLAIM ID IS STABLE. figrecipe gives every save a fresh random figure id,
so a claim keyed by it would be orphaned by each redraw. The claim id is the
figure's LaTeX label (``fig:accuracy``), else the source image's
project-relative path: what stays the same when the figure is redrawn
(:func:`stable_claim_id`). Every registration also withdraws the figure
claims THIS script registered for the same document that are no longer in
the current set (a removed or relabelled figure, or one registered under a
figrecipe id by an older version). Claims registered by anyone else are never
touched: the script recognises its own by ``metadata.schema``.

WHAT. For every ``figures`` entry with a source image -- one made with
figrecipe inside a Clew session (the recipe says ``clew_tracked: true``), or
one without a recipe, keyed by its file stem, whose image some run may have
saved (``stx.io.save``, a composed and cropped figure) --
``scitex_clew.add_claim`` registers ``claim_type="figure"``,
``claim_id=<stable id>``, ``source_file=<the source image>``, located at the
figure's ``\label`` in its caption file and stating ``\ref{<label>}``. Clew
resolves the producing session from the image's content hash. When it knows none (the image was not written by a
recorded run, or changed since), the claim is withdrawn again: a figure claim
is only kept when it links to its producing session. A figure id that
already names a claim of another type is left alone (never overwritten or
withdrawn). An image that already has a figure claim registered by someone
else (the author) gets no second claim: that claim's id is written back as
the figure's ``claim_id`` and receives the figure's box in ``anchors``, and a
claim this script registered for the image earlier is withdrawn.

Skipped, with a notice, when scitex-clew is not installed or the host has no
claim store for the project. Never fatal: the PDF and its anchors are fine
without figure claims.
"""

from __future__ import annotations

import argparse
import functools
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

#: Each document (its PDF's stem, see :func:`document_of`) and its directory.
DOC_DIRS = {
    "manuscript": "01_manuscript",
    "supplementary": "02_supplementary",
    "revision": "03_revision",
}

#: A main figure caption (``01.tex``, ``01_Accuracy.tex``), not a panel's.
_MAIN_CAPTION = re.compile(r"^\d+(?:_.*)?$")


def exports_once(function):
    """Rewrite Clew's ``claims.json`` once after *function*, not once per figure.

    Each ``add_claim`` rewrites the whole file, which takes minutes per figure in
    a project with thousands of claims. When that last rewrite fails, the claims
    are stored all the same: it is reported, and the outcomes are returned.
    """

    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        try:
            import scitex_clew as clew
        except ImportError:
            return function(*args, **kwargs)  # says itself that Clew is missing
        finished = False
        outcomes = []
        try:
            with clew.claims_batch():
                outcomes = function(*args, **kwargs)
                finished = True
        except Exception as exc:  # noqa: BLE001 - reported; the claims are stored
            if not finished:
                raise
            print(
                f"WARN:     figure claims: claims.json was not updated: "
                f"{type(exc).__name__}: {exc}",
                file=sys.stderr,
            )
        return outcomes

    return wrapper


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


def stable_claim_id(figure: dict, figure_id: str) -> str:
    """The figure's claim id: one that survives a redraw.

    The LaTeX label when the figure has one, else the source image's
    project-relative path, else (neither known) the figure id.
    """
    return figure.get("label") or figure.get("source_image") or figure_id


def document_of(anchors_file: Path) -> str:
    """The document an anchors file belongs to (``manuscript`` for
    ``manuscript.pdf-anchors.json``), so that one document's registration
    never withdraws another document's figure claims."""
    return anchors_file.name.split(".", 1)[0]


def is_own(claim, document: str) -> bool:
    """Whether *claim* is a figure claim this script registered for *document*.

    A claim from an older version carries no ``document``: it counts as own for
    every document, so its stale ids are withdrawn by the next registration.
    """
    metadata = getattr(claim, "metadata", None) or {}
    return (
        claim.claim_type == "figure"
        and metadata.get("schema") == METADATA_SCHEMA
        and metadata.get("document", document) == document
    )


def is_writer_figure_claim(claim) -> bool:
    """Whether *claim* is a figure claim this script registered (any document)."""
    metadata = getattr(claim, "metadata", None) or {}
    return claim.claim_type == "figure" and metadata.get("schema") == METADATA_SCHEMA


def covering_figure_claims(claims) -> dict:
    """``{image sha256: claim id}`` of active figure claims that this script did
    not register (an author's own figure claim)."""
    covered = {}
    for claim in claims:
        if claim.claim_type != "figure" or is_writer_figure_claim(claim):
            continue
        key = _file_key(claim.source_file) if claim.source_file else None
        if key:
            covered.setdefault(key, claim.claim_id)
    return covered


def register(
    anchors_file: Path, project_root: Path, manuscript_tex: Path | None = None
) -> list:
    """Register the figure claims; return ``[(figure_id, outcome), ...]``.

    A withdrawn stale claim is reported as ``(claim_id, "withdrawn: ...")``.
    """
    payload = json.loads(anchors_file.read_text(encoding="utf-8"))
    figures = payload.get("figures") or {}
    outcomes = register_figures(
        figures,
        payload.setdefault("anchors", {}),
        document_of(anchors_file),
        project_root,
        manuscript_tex,
        withdraw=True,
    )
    if any(fig.get("claim_id") for fig in figures.values()):
        tmp = anchors_file.with_name(anchors_file.name + ".tmp")
        tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, anchors_file)
    return outcomes


def figures_from_sources(project_root: Path, doc_dir: str) -> dict:
    """``{figure_id: entry}`` for the figures a document's captions declare.

    The same entries the anchors file gives after the compile (label, image,
    source image, recipe), read from the sources: each main caption
    ``<doc>/contents/figures/caption_and_media/<stem>.tex`` and the
    ``jpg_for_compilation/<stem>.jpg`` it will include. No page or box.
    """
    from _figure_anchors import describe_image

    media = project_root / doc_dir / "contents" / "figures" / "caption_and_media"
    figures: dict = {}
    if not media.is_dir():
        return figures
    for caption in sorted(media.glob("*.tex")):
        if not _MAIN_CAPTION.match(caption.stem):
            continue  # a panel caption (01a_...) belongs to its figure
        image = media / "jpg_for_compilation" / f"{caption.stem}.jpg"
        entry = describe_image(image, project_root)
        figures.setdefault(entry.pop("id"), entry)
    return figures


@exports_once
def register_from_sources(project_root: Path) -> list:
    """Register every document's figure claims BEFORE the compile.

    :func:`register` needs the anchors file, so it runs after the PDF
    exists; a sentence claim registered before it (``\\sclaim`` resting on a
    figure) then named a figure claim that did not exist yet and showed
    SUPPORT_MISSING until the next compile. This registers the same claims
    (same ids, same documents) from the sources first. It never withdraws:
    the post-PDF :func:`register` still decides what is current.
    """
    outcomes = []
    for document, doc_dir in DOC_DIRS.items():
        figures = figures_from_sources(project_root, doc_dir)
        if figures:
            outcomes += register_figures(
                figures, {}, document, project_root, None, withdraw=False
            )
    return outcomes


@exports_once
def register_figures(
    figures: dict,
    anchors: dict,
    document: str,
    project_root: Path,
    manuscript_tex: Path | None = None,
    withdraw: bool = True,
) -> list:
    """Register the candidate ``figures`` of ``document``; ``[(id, outcome)]``.

    Writes each registered claim id back as ``figures[<id>]["claim_id"]`` and
    copies the figure's box in ``anchors``. With ``withdraw``, this script's
    own claims for ``document`` that are not current are withdrawn.
    """
    candidates = {fid: fig for fid, fig in figures.items() if is_candidate(fig)}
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
    by_id = {c.claim_id: c for c in active}
    covered = covering_figure_claims(active)
    kept = set()
    for fid, fig in candidates.items():
        cid = stable_claim_id(fig, fid)
        owner = covered.get(_file_key(project_root / fig["source_image"]))
        if owner:
            # One figure, one claim: the author already registered this image
            # under their own id. A second claim for the same figure would make
            # the Live Paper bundle export refuse both (same figure file).
            # Frame the author's claim instead: give it the figure's box. A
            # claim this script registered for it earlier is withdrawn below.
            fig["claim_id"] = owner
            if owner not in anchors and fid in anchors:
                anchors[owner] = dict(anchors[fid])
            outcomes.append((fid, f"skipped: figure claim {owner} covers this image"))
            continue
        holder = by_id.get(cid)
        if holder is not None and not is_own(holder, document):
            # The id names a claim this script does not own here (another
            # claim type, someone else's figure claim, or this script's claim
            # for ANOTHER document): never overwritten or withdrawn from here.
            if holder.claim_type != "figure":
                kind = f"a {holder.claim_type} claim"
            elif is_writer_figure_claim(holder):
                kind = "a figure claim of another document"
            else:
                kind = "a figure claim registered by someone else"
            outcomes.append((fid, f"skipped: claim id {cid} already names {kind}"))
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
                    claim_id=cid,
                    metadata={
                        "schema": METADATA_SCHEMA,
                        "document": document,
                        "figure_id": fid,
                        "recipe": fig.get("recipe"),
                        "image": fig.get("image"),
                    },
                )
            if claim.source_session:
                kept.add(cid)
                fig["claim_id"] = cid
                if cid != fid and fid in anchors:
                    anchors[cid] = dict(anchors[fid])
                outcomes.append(
                    (fid, f"registered as {cid} (session {claim.source_session})")
                )
            else:  # no lineage: withdrawn below with the other stale claims
                outcomes.append(
                    (fid, "not registered: Clew knows no run that produced this image")
                )
        except Exception as exc:  # noqa: BLE001 - reported; figure claims are optional
            outcomes.append((fid, f"not registered: {type(exc).__name__}: {exc}"))
    # This script's own figure claims for this document that are not in the
    # current set: the old random id of a redrawn figure, a removed or
    # relabelled figure, a claim without lineage, one an author claim covers.
    if not withdraw:
        return outcomes
    for claim in clew.list_claims(limit=1_000_000):
        if claim.claim_id not in kept and is_own(claim, document):
            clew.remove_claim(claim.claim_id)
            outcomes.append((claim.claim_id, "withdrawn: not a current figure claim"))
    return outcomes


@exports_once
def refresh() -> list:
    """Re-register this script's figure claims against the images as they are NOW.

    Run BEFORE the compile writes the provenance marks (``clew export-tex``).
    :func:`register` runs after the PDF exists, because it needs the anchors
    file; on the first compile after a figure was redrawn, the marks were
    therefore computed from the claim of the OLD image (its hash no longer
    matches: a red bar), and only the next compile showed the redrawn figure
    green. Each claim is registered again with the fields it was registered
    with, so Clew takes the current image's hash and producing run. A claim
    whose image Clew now knows no producing run for is withdrawn, as
    :func:`register` would. Returns ``[(claim_id, outcome), ...]``.
    """
    if claims_store_unavailable():
        return []
    try:
        import scitex_clew as clew
    except ImportError:
        return []
    outcomes = []
    for claim in clew.list_claims(limit=1_000_000):
        if not is_writer_figure_claim(claim) or not claim.source_file:
            continue
        if not Path(claim.source_file).is_file():
            continue  # left to register(): it reports a missing image
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                fresh = clew.add_claim(
                    claim.file_path,
                    "figure",
                    line_number=claim.line_number,
                    claim_value=claim.claim_value,
                    source_file=claim.source_file,
                    claim_id=claim.claim_id,
                    metadata=claim.metadata,
                )
        except Exception as exc:  # noqa: BLE001 - reported; figure claims are optional
            outcomes.append(
                (claim.claim_id, f"not refreshed: {type(exc).__name__}: {exc}")
            )
            continue
        if fresh.source_session:
            outcomes.append(
                (claim.claim_id, f"refreshed (session {fresh.source_session})")
            )
        else:
            clew.remove_claim(claim.claim_id)
            outcomes.append(
                (claim.claim_id, "withdrawn: Clew knows no run that produced this image")
            )
    return outcomes


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--anchors", type=Path, help="<pdf>-anchors.json")
    parser.add_argument(
        "--from-sources",
        action="store_true",
        help="register the figure claims from the caption files before the "
        "compile (so sentence claims resting on them find them); needs no "
        "anchors file and never withdraws",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="re-register the existing figure claims against the current images "
        "(before the provenance marks are written); needs no anchors file",
    )
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--manuscript-tex",
        type=Path,
        default=None,
        help="file to locate a figure in when it has no caption file",
    )
    args = parser.parse_args(argv)
    if args.from_sources:
        for fid, outcome in register_from_sources(args.project_root.resolve()):
            print(f"INFO:     Figure claim {fid}: {outcome}")
        return 0
    if args.refresh:
        for cid, outcome in refresh():
            print(f"INFO:     Figure claim {cid}: {outcome}")
        return 0
    if args.anchors is None:
        parser.error("--anchors is required unless --refresh is given")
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
