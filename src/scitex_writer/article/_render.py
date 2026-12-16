#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/article/_render.py

"""Render an article bundle to PDF in a layout profile (scitex-article class).

Writes, beside the PDF (default ``<bundle dir>/<bundle stem>.pdf``):

- ``<stem>.tex`` -- the self-contained XeLaTeX source (class embedded);
- ``<stem>.pdf-anchors.json`` -- where each claim is printed
  (``scitex-writer.pdf-anchors/v1``, the Live Paper contract);
- ``<stem>.claims.json`` -- the bundle's claims as ``scitex-clew.claims/v1``
  rows, each with its PDF anchor.

The compile is Writer's confined content compile (``compile.content``,
latexmk + XeLaTeX), so it needs ``latexmk``, ``xelatex``, a few LaTeX packages
(texlive-latex-extra) and the Japanese fonts on this machine; without them the ``.tex`` is still written
and the result says ``error_kind: "engine_unavailable"``.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from ._bundle import BundleError, check_bundle, load_bundle, resolve_inside, sha256_file
from ._profile import ProfileError, resolve_profile
from ._tex import build_tex, claim_text, figure_file_names

CLAIMS_SCHEMA = "scitex-clew.claims/v1"


def engine_status(fonts: dict | None = None) -> dict:
    """What a PDF render needs and whether this machine has it.

    ``fonts``: ``{"serif": ..., "sans": ...}`` font families to look for
    (default: those of the default layout profile).

    ``{"available": bool, "missing": [...]}``; ``missing`` names each absent
    binary, TeX package or font so the message can say what to install.
    """
    missing = [b for b in ("latexmk", "xelatex") if shutil.which(b) is None]
    kpsewhich = shutil.which("kpsewhich")
    if not missing and kpsewhich:
        for package in (
            "fontspec.sty",
            "stfloats.sty",
            "titlesec.sty",
            "fancyhdr.sty",
            "enumitem.sty",
        ):
            found = subprocess.run(
                [kpsewhich, package], capture_output=True, text=True, timeout=30
            )
            if found.returncode != 0 or not found.stdout.strip():
                missing.append(f"TeX package {package}")
    fc_list = shutil.which("fc-list")
    if fc_list:
        families = (fonts or resolve_profile()["fonts"]).values()
        for family in sorted(set(families)):
            found = subprocess.run(
                [fc_list, family], capture_output=True, text=True, timeout=30
            )
            if not found.stdout.strip():
                missing.append(f"font {family}")
    return {"available": not missing, "missing": missing}


def _job_name(stem: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "-", stem) or "article"


def _emit_anchors(aux: Path, pdf: Path, out: Path) -> dict:
    """Writer's emit_claim_anchors.py, the same writer of every anchors file."""
    from .._compile.content import _get_scripts_dir

    script = _get_scripts_dir() / "python" / "emit_claim_anchors.py"
    done = subprocess.run(
        [
            sys.executable,
            str(script),
            "--aux",
            str(aux),
            "--pdf",
            str(pdf),
            "--out",
            str(out),
            "--project-root",
            str(aux.parent),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if done.returncode != 0 or not out.is_file():
        raise RuntimeError(f"claim anchors failed: {done.stderr.strip()[-500:]}")
    return json.loads(out.read_text(encoding="utf-8"))


def claims_rows(bundle: dict, pdf_name: str, anchors: dict | None) -> list[dict]:
    """The bundle's claims as scitex-clew claim rows (SERI's claims.json shape)."""
    rows = []
    for claim in bundle.get("claims", []):
        source = claim["source"]
        row = {
            "claim_id": claim["id"],
            "file_path": pdf_name,
            "claim_type": "value",
            "claim_value": " ".join(
                b for b in (claim.get("label", ""), claim_text(claim)) if b
            ),
            "value": claim["value"],
            "unit": claim.get("unit", ""),
            "source_file": source["file"],
            "source_hash": source["sha256"],
            # clew locator syntax: "." = the claim's bare scalar value.
            "source_keys": {".": source["location"]},
        }
        if anchors and claim["id"] in anchors:
            row["anchor"] = anchors[claim["id"]]
        rows.append(row)
    return rows


def _check_sources(bundle: dict, source_root: Path) -> list[str]:
    stale = []
    for claim in bundle.get("claims", []):
        source = claim["source"]
        path = resolve_inside(source_root, source["file"])
        if not path.is_file():
            stale.append(
                f"claim {claim['id']}: source {source['file']} not found under {source_root}"
            )
        elif sha256_file(path) != source["sha256"]:
            stale.append(
                f"claim {claim['id']}: source {source['file']} changed since the value was taken"
            )
    return stale


def render(
    bundle: str | Path | dict,
    output: str | Path | None = None,
    *,
    base_dir: str | Path | None = None,
    source_root: str | Path | None = None,
    profile: str | Path | dict | None = None,
    project_root: str | Path | None = None,
    tex_only: bool = False,
    timeout: int = 180,
) -> dict:
    """Typeset an article bundle to PDF (see the module docstring for outputs).

    Args:
        bundle: Path to the bundle JSON, or the bundle dict (then ``base_dir``
            is required for figures and ``output`` for where to write).
        output: PDF path (default ``<bundle dir>/<bundle stem>.pdf``).
        base_dir: Directory figure paths are relative to (default: the bundle
            file's directory).
        source_root: If given, every claim's source file is re-hashed under
            it, and a missing or changed source refuses the render.
        profile: Layout profile: a name, a YAML path or a dict. Default:
            the bundle's ``profile``, else ``article_profile`` in the
            project's then the user's ``.scitex/writer/config.yaml``, else
            ``SCITEX_WRITER_ARTICLE_PROFILE``, else ``paper``.
        project_root: Project whose ``.scitex/writer/{profiles,config.yaml}``
            win over the user's (default: the git repository holding the
            bundle, if any).
        tex_only: Write the ``.tex`` (and stage figures) without compiling.
        timeout: Compile timeout, seconds.

    Returns:
        ``{"success", "pdf", "tex", "anchors", "claims", "profile",
        "message"}``; on failure also ``error_kind`` (``invalid_bundle`` /
        ``invalid_profile`` / ``stale_source`` / ``engine_unavailable`` /
        ``compile_failed``) and ``problems``.
    """
    if isinstance(bundle, dict):
        if output is None or base_dir is None:
            raise ValueError("A bundle given as a dict needs output= and base_dir=.")
        data, base = bundle, Path(base_dir)
        pdf = Path(output)
    else:
        bundle_path = Path(bundle)
        data = load_bundle(bundle_path)
        base = Path(base_dir) if base_dir else bundle_path.parent
        pdf = Path(output) if output else bundle_path.with_suffix(".pdf")
    pdf = pdf.resolve()
    tex = pdf.with_suffix(".tex")
    result = {
        "success": False,
        "pdf": None,
        "tex": str(tex),
        "anchors": None,
        "claims": None,
        "profile": None,
    }

    try:
        check_bundle(data, base)
    except BundleError as error:
        return {
            **result,
            "tex": None,
            "error_kind": "invalid_bundle",
            "problems": error.problems,
            "message": str(error),
        }
    if source_root is not None:
        stale = _check_sources(data, Path(source_root))
        if stale:
            return {
                **result,
                "tex": None,
                "error_kind": "stale_source",
                "problems": stale,
                "message": "; ".join(stale),
            }

    try:
        layout = resolve_profile(
            profile, bundle=data, project_root=project_root, start=base
        )
    except ProfileError as error:
        return {
            **result,
            "tex": None,
            "error_kind": "invalid_profile",
            "problems": [str(error)],
            "message": str(error),
        }
    result["profile"] = {"name": layout.get("name"), "source": layout["_source"]}

    pdf.parent.mkdir(parents=True, exist_ok=True)
    latex = build_tex(data, layout)
    tex.write_text(latex, encoding="utf-8")
    staged = figure_file_names(data)
    figures = {
        staged[f["id"]]: resolve_inside(base, f["file"]).read_bytes()
        for f in data.get("figures", [])
    }
    figure_dir = pdf.parent / "figures"
    if figures:  # so the written .tex rebuilds beside its figures
        figure_dir.mkdir(exist_ok=True)
        for name, content in figures.items():
            (figure_dir / name).write_bytes(content)
    if tex_only:
        return {**result, "success": True, "message": f"Wrote {tex} (not compiled)."}

    engine = engine_status(layout["fonts"])
    if not engine["available"]:
        return {
            **result,
            "error_kind": "engine_unavailable",
            "problems": engine["missing"],
            "message": "Cannot typeset the article: missing "
            + ", ".join(engine["missing"])
            + f". The LaTeX source is at {tex}; install latexmk, TeX Live XeLaTeX "
            "(texlive-xetex, texlive-latex-extra) and the Noto CJK JP fonts (fonts-noto-cjk), or compile "
            "it where they are installed.",
        }

    from ..compile import content as compile_content

    compiled = compile_content(
        latex,
        name=_job_name(pdf.stem),
        timeout=timeout,
        keep_aux=True,
        latex_program="xelatex",
        figures=figures,
    )
    try:
        if not compiled.success or not compiled.output_pdf:
            log = (
                Path(compiled.log_file).read_text(encoding="utf-8", errors="replace")[
                    -3000:
                ]
                if compiled.log_file
                else ""
            )
            return {
                **result,
                "error_kind": "compile_failed",
                "problems": [compiled.message],
                "message": f"{compiled.message}\n{compiled.stderr}\n{log}".strip(),
            }
        shutil.copyfile(compiled.output_pdf, pdf)
        anchors_path = pdf.with_name(f"{pdf.stem}.pdf-anchors.json")
        aux = Path(compiled.output_pdf).with_suffix(".aux")
        payload = _emit_anchors(aux, pdf, anchors_path)
        claims_path = pdf.with_name(f"{pdf.stem}.claims.json")
        claims_path.write_text(
            json.dumps(
                {
                    "schema": CLAIMS_SCHEMA,
                    "claims": claims_rows(data, pdf.name, payload["anchors"]),
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    finally:
        if compiled.temp_dir:
            shutil.rmtree(compiled.temp_dir, ignore_errors=True)
    return {
        **result,
        "success": True,
        "pdf": str(pdf),
        "anchors": str(anchors_path),
        "claims": str(claims_path),
        "message": f"Rendered {pdf}",
    }


__all__ = ["claims_rows", "engine_status", "render"]

# EOF
