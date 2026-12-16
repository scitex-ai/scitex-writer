#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/magazine/test_magazine.py

"""Magazine article bundle -> scitex-magazine.cls -> PDF.

The sample bundle (src/scitex_writer/magazine/examples/sample-ja) is a small
Japanese article: two sections, one full-width table whose cells cite
claims, one figure, four claims on a source CSV. The .tex generation is
always tested; the PDF test needs latexmk + XeLaTeX + the Noto CJK JP fonts
and is skipped, with the reason, where they are absent.
"""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner

from scitex_writer import magazine
from scitex_writer._cli import main_group as cli_main
from scitex_writer.magazine._tex import escape, format_date

SAMPLE_DIR = Path(magazine.__file__).parent / "examples" / "sample-ja"
SAMPLE = SAMPLE_DIR / "article.json"


@pytest.fixture()
def bundle() -> dict:
    return magazine.load_bundle(SAMPLE)


@pytest.fixture()
def sample_copy(tmp_path) -> Path:
    target = tmp_path / "sample"
    shutil.copytree(SAMPLE_DIR, target)
    return target / "article.json"


# ---------------------------------------------------------------- bundle


def test_sample_bundle_is_valid(bundle):
    assert bundle["schema"] == magazine.SCHEMA_ID
    assert magazine.validate_bundle(bundle, SAMPLE_DIR) == []


def test_schema_file_is_a_valid_json_schema():
    from jsonschema import Draft202012Validator

    Draft202012Validator.check_schema(magazine.load_schema())


def test_schema_violation_is_reported_with_its_path(bundle):
    del bundle["issue"]["date"]
    bundle["claims"][0]["source"]["sha256"] = "not-a-hash"
    problems = magazine.validate_bundle(bundle)
    assert any(p.startswith("issue:") and "'date'" in p for p in problems)
    assert any(p.startswith("claims/0/source/sha256:") for p in problems)


def test_cross_references_are_checked(bundle):
    bundle["sections"][0]["body"] += "\n\n{{claim:F99}}\n\n{{figure:NOPE}}"
    bundle["tables"][0]["rows"][0][2] = {"claim": "F98"}
    bundle["tables"][0]["rows"][1] = ["only one cell"]
    problems = magazine.validate_bundle(bundle)
    assert any("{{claim:F99}} names no claim" in p for p in problems)
    assert any("{{figure:NOPE}} names no figure" in p for p in problems)
    assert any("claim 'F98' is not defined" in p for p in problems)
    assert any("1 cells for 5 columns" in p for p in problems)


def test_duplicate_ids_are_refused(bundle):
    bundle["claims"].append(copy.deepcopy(bundle["claims"][0]))
    assert "id 'F01' is defined more than once" in magazine.validate_bundle(bundle)


def test_figure_hash_and_location_are_checked(bundle, tmp_path):
    bundle["figures"][0]["sha256"] = "0" * 64
    problems = magazine.validate_bundle(bundle, SAMPLE_DIR)
    assert any("does not match its recorded hash" in p for p in problems)
    bundle["figures"][0]["file"] = "../../outside.png"
    problems = magazine.validate_bundle(bundle, SAMPLE_DIR)
    assert any("leaves the bundle directory" in p for p in problems)


# ---------------------------------------------------------------- .tex


def test_tex_has_the_magazine_layout(bundle):
    tex = magazine.build_tex(bundle)
    assert r"\begin{filecontents*}[overwrite]{scitex-magazine.cls}" in tex
    assert tex.index("filecontents*") < tex.index(r"\documentclass{scitex-magazine}")
    assert r"\magazinecjkfonts{Noto Serif CJK JP}{Noto Sans CJK JP}" in tex
    assert r"\magazinepublication{調査月報}" in tex
    assert r"\magazineissue{2027年1月号（サンプル）}" in tex
    assert r"\magazinedate{2027年1月}" in tex
    assert tex.count(r"\section{") == 2
    assert r"\subsection*{先行き}" in tex
    assert r"\begin{table*}[!b]" in tex  # the full-width table
    assert r"\begin{figure}[tbp]" in tex  # the column figure
    assert r"\includegraphics[width=0.95\columnwidth]{figures/fig-01.png}" in tex
    assert r"\magazinesource{静岡労働局" in tex
    assert r"\magazinenote{前期は前月" in tex
    assert r"\begin{itemize}" in tex and r"\textbf{減少}" in tex


def test_claims_are_cited_per_number(bundle):
    tex = magazine.build_tex(bundle)
    assert (
        r"\magclaim{F01}{1.10倍}" in tex
    )  # {{claim:F01}}: value + unit from the claim
    assert r"97.8\magclaimref{F03}" in tex  # [F03]: marker after a typed number
    assert r"\magclaim{F04}{1,834}" in tex  # a table cell's own text
    assert r"\magclaim{F02}{2.4}" in tex  # a table cell defaults to the display value
    assert r"\begin{magazineclaims}{根拠一覧}" in tex
    assert r"\magazineclaim{F01}{有効求人倍率 2026年11月 1.10倍" in tex
    assert "row id=jobs\\_ratio・column value" in tex


def test_floats_are_placed_where_named_else_at_the_end(bundle):
    tex = magazine.build_tex(bundle)
    assert tex.index(r"\begin{table*}") < tex.index(r"\section{生産と住宅}")
    bundle["sections"][0]["body"] = bundle["sections"][0]["body"].replace(
        "{{table:T1}}", ""
    )
    tex = magazine.build_tex(bundle)
    assert tex.index(r"\begin{table*}") > tex.index(r"\section{生産と住宅}")


def test_english_labels_and_style_options(bundle):
    bundle["lang"] = "en"
    bundle["issue"]["date"] = "2027-01-05"
    bundle["style"] = {
        "claim_marks": "none",
        "claims_list": False,
        "fonts": {"serif": "IPAexMincho"},
    }
    tex = magazine.build_tex(bundle)
    assert r"\magazinedate{5 January 2027}" in tex
    assert r"\renewcommand\figurename{Figure}" in tex
    assert r"\magazineclaimmarks{none}" in tex
    assert r"\magazineclaim{F01}" not in tex
    assert r"\magazinecjkfonts{IPAexMincho}{Noto Sans CJK JP}" in tex


def test_text_is_escaped():
    assert escape("50% & $1 #2 a_b {x} ~^\\") == (
        r"50\% \& \$1 \#2 a\_b \{x\} \textasciitilde{}\textasciicircum{}\textbackslash{}"
    )
    assert format_date("2027-01", "ja") == "2027年1月"


def test_tex_only_render_writes_tex_and_figures(sample_copy, tmp_path):
    out = tmp_path / "out" / "issue.pdf"
    result = magazine.render_article(sample_copy, out, tex_only=True)
    assert result["success"], result
    assert (
        Path(result["tex"])
        .read_text(encoding="utf-8")
        .startswith("% Generated by scitex-writer")
    )
    assert (out.parent / "figures" / "fig-01.png").is_file()


def test_invalid_bundle_is_refused_with_problems(sample_copy):
    data = json.loads(sample_copy.read_text(encoding="utf-8"))
    data["sections"] = []
    sample_copy.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    result = magazine.render_article(sample_copy, tex_only=True)
    assert not result["success"] and result["error_kind"] == "invalid_bundle"
    assert any(p.startswith("sections:") for p in result["problems"])


def test_stale_source_is_refused(sample_copy):
    csv = sample_copy.parent / "data" / "indicators.csv"
    csv.write_text(
        csv.read_text(encoding="utf-8").replace("1.10", "1.20"), encoding="utf-8"
    )
    result = magazine.render_article(
        sample_copy, tex_only=True, source_root=sample_copy.parent
    )
    assert result["error_kind"] == "stale_source"
    assert all("changed since the value was taken" in p for p in result["problems"])


# ---------------------------------------------------------------- CLI


def test_cli_render_article_tex_only_and_dry_run(sample_copy):
    runner = CliRunner()
    done = runner.invoke(
        cli_main, ["render-article", str(sample_copy), "--dry-run", "--json"]
    )
    assert done.exit_code == 0, done.output
    assert json.loads(done.output) == {"valid": True, "problems": []}
    done = runner.invoke(
        cli_main, ["render-article", str(sample_copy), "--tex-only", "--json"]
    )
    assert done.exit_code == 0, done.output
    assert json.loads(done.output)["tex"].endswith("article.tex")


# ---------------------------------------------------------------- PDF

_ENGINE = magazine.engine_status()


@pytest.mark.skipif(
    not _ENGINE["available"],
    reason="render-article PDF test needs latexmk + XeLaTeX + Noto CJK JP fonts; missing: "
    + ", ".join(_ENGINE["missing"]),
)
def test_sample_renders_to_pdf_with_claim_anchors(sample_copy, tmp_path):
    out = tmp_path / "pdf" / "sample.pdf"
    result = magazine.render_article(sample_copy, out, source_root=sample_copy.parent)
    assert result["success"], result["message"]
    pdf = Path(result["pdf"])
    assert pdf.read_bytes().startswith(b"%PDF")
    anchors = json.loads(Path(result["anchors"]).read_text(encoding="utf-8"))
    assert anchors["schema"] == "scitex-writer.pdf-anchors/v1"
    assert {"F01", "F02", "F03", "F04"} <= set(anchors["anchors"])
    claims = json.loads(Path(result["claims"]).read_text(encoding="utf-8"))
    assert claims["schema"] == "scitex-clew.claims/v1"
    assert all(
        row["file_path"] == "sample.pdf" and "anchor" in row for row in claims["claims"]
    )


# EOF
