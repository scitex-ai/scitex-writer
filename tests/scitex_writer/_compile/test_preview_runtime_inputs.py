"""A deferred TeX file survives preview staging and invalidates the cached PDF."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from scitex_writer._compile._turned_off import COMPILE_SLOTS_ENV
from scitex_writer._django.handlers.preview import handle_section_preview
from scitex_writer._django.services import ProjectState

from ._slot_support import new_slot, workers
from .test__turned_off import _post

SECTION = "01_manuscript/contents/abstract.tex"


def _preview(paper, body):
    request = _post("/api/preview", {"section_path": SECTION, "content": body})
    return json.loads(handle_section_preview(request, ProjectState(paper)).content)


@pytest.fixture(params=("local", "worker"))
def preview_workspace(tmp_path, request):
    paper = tmp_path / "paper"
    paper.mkdir()
    if request.param == "local":
        yield paper
        return
    engine = Path(__file__).resolve().parents[3]
    slot = new_slot(tmp_path / "slot")
    before = os.environ.get(COMPILE_SLOTS_ENV)
    os.environ[COMPILE_SLOTS_ENV] = str(slot)
    try:
        with workers(slot, engine, tmp_path / "worker"):
            yield paper
    finally:
        if before is None:
            os.environ.pop(COMPILE_SLOTS_ENV, None)
        else:
            os.environ[COMPILE_SLOTS_ENV] = before


@pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("latexmk", "pdftotext")),
    reason="latexmk and pdftotext are needed",
)
def test_preview_renders_a_deferred_preamble_input_and_refreshes_on_edit(
    preview_workspace,
):
    tmp_path = preview_workspace
    # Arrange
    section = tmp_path / SECTION
    section.parent.mkdir(parents=True)
    body = r"Recorded value: \stxTestDeferredValue{}."
    section.write_text(body)
    (section.parents[1] / "base.tex").write_text(
        "\\documentclass{article}\n"
        "\\newcommand{\\stxTestDeferredValue}{\\input{./00_shared/group/runtime.tex}}\n"
        "\\begin{document}\n\\end{document}\n"
    )
    runtime = tmp_path / "00_shared/group/runtime.tex"
    runtime.parent.mkdir(parents=True)
    runtime.write_text("\\input{00_shared/group/value.tex}%\n")
    value = runtime.with_name("value.tex")
    value.write_text("BeforeValue%\n")
    first = _preview(tmp_path, body)
    value.write_text("AfterValue%\n")

    # Act
    second = _preview(tmp_path, body)

    # Assert
    rendered = []
    for result in (first, second):
        if result["success"]:
            pdf = tmp_path / ".preview" / f"section-{result['preview_id']}.pdf"
            rendered.append(
                subprocess.check_output(
                    ["pdftotext", str(pdf), "-"], text=True, timeout=10
                )
            )
        else:
            rendered.append(result.get("error", "Preview failed"))
    assert (
        first["success"],
        second["success"],
        first.get("preview_id") != second.get("preview_id"),
        "BeforeValue" in rendered[0],
        "AfterValue" in rendered[1],
    ) == (True, True, True, True, True)
