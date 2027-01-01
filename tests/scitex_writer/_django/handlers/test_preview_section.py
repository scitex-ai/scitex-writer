"""Preview validation stops confined-path failures before any compiler runs."""

import json
import shutil
import subprocess

import pytest
from django.test import RequestFactory

from scitex_writer._django.handlers.preview import (
    handle_section_pdf,
    handle_section_preview,
)
from scitex_writer._django.services import ProjectState


@pytest.mark.parametrize("body", ["null", "[]", "not-json", "{}"])
def test_malformed_preview_requests_are_rejected(tmp_path, body):
    # Arrange
    project = ProjectState(tmp_path)
    request = RequestFactory().post(
        "/api/preview", data=body, content_type="application/json"
    )
    # Act
    response = handle_section_preview(request, project)
    # Assert
    assert response.status_code == 400


def test_section_outside_project_is_refused_before_compilation(tmp_path):
    # Arrange
    project = ProjectState(tmp_path / "owned")
    project.project_dir.mkdir()
    foreign = tmp_path / "foreign.tex"
    foreign.write_text("private")
    request = RequestFactory().post(
        "/api/preview",
        data=json.dumps({"section_path": "../foreign.tex", "content": "ignored"}),
        content_type="application/json",
    )
    # Act
    response = handle_section_preview(request, project)
    # Assert
    assert response.status_code == 403


def test_preview_directory_cannot_redirect_output_outside_project(tmp_path):
    # Arrange
    root = tmp_path / "owned"
    root.mkdir()
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    (root / "abstract.tex").write_text("Abstract")
    (root / ".preview").symlink_to(foreign, target_is_directory=True)
    request = RequestFactory().post(
        "/api/preview",
        data=json.dumps({"section_path": "abstract.tex", "content": "Abstract"}),
        content_type="application/json",
    )
    # Act
    response = handle_section_preview(request, ProjectState(root))
    # Assert
    assert response.status_code == 403


@pytest.mark.parametrize("preview_id", ["../foreign", "", "/tmp/foreign.pdf"])
def test_preview_download_accepts_only_server_artifact_ids(tmp_path, preview_id):
    # Arrange
    request = RequestFactory().get("/api/preview/pdf", {"preview_id": preview_id})
    # Act
    response = handle_section_pdf(request, ProjectState(tmp_path))
    # Assert
    assert response.status_code == 403


def test_preview_download_cannot_follow_a_foreign_artifact_symlink(tmp_path):
    # Arrange
    root = tmp_path / "owned"
    (root / ".preview").mkdir(parents=True)
    foreign = tmp_path / "foreign.pdf"
    foreign.write_bytes(b"private")
    artifact_id = "a" * 32
    (root / ".preview" / f"section-{artifact_id}.pdf").symlink_to(foreign)
    request = RequestFactory().get("/api/preview/pdf", {"preview_id": artifact_id})
    # Act
    response = handle_section_pdf(request, ProjectState(root))
    # Assert
    assert response.status_code == 403


def test_a_downloaded_section_is_named_a_preview(tmp_path):
    # Arrange
    artifact_id = "a" * 32
    (tmp_path / ".preview").mkdir()
    (tmp_path / ".preview" / f"section-{artifact_id}.pdf").write_bytes(b"%PDF-1.5")
    request = RequestFactory().get(
        "/api/preview/pdf", {"preview_id": artifact_id, "download": "1"}
    )
    # Act
    response = handle_section_pdf(request, ProjectState(tmp_path))
    # Assert
    assert 'filename="section-preview.pdf"' in response["Content-Disposition"]


# --- a failed section compile explains itself ---------------------------------

WRAPPER_HEAD = "\\documentclass{article}\n\\begin{document}\n"
SECTION_BODY = "First line.\nSecond line uses \\undefinedmacro here.\n"
LATEX_LOG = (
    "This is pdfTeX\n"
    "! Undefined control sequence.\n"
    "l.4 Second line uses \\undefinedmacro\n"
    "                                      here.\n"
)


def _failed_preview(tmp_path, *, log=LATEX_LOG, exit_code=12):
    from scitex_writer._dataclasses import CompilationResult

    name = "section-" + "b" * 32
    (tmp_path / f"{name}.tex").write_text(
        WRAPPER_HEAD + SECTION_BODY + "\\end{document}\n"
    )
    log_file = tmp_path / f"{name}.log"
    log_file.write_text(log)
    result = CompilationResult(
        success=False,
        exit_code=exit_code,
        stdout="",
        stderr="",
        log_file=log_file,
        temp_dir=tmp_path,
        message=f"Compilation failed with exit code {exit_code}",
    )
    return result, name


def test_a_latex_error_in_a_section_is_reported_as_a_latex_error(tmp_path):
    # Arrange
    from scitex_writer._django.handlers.preview import _preview_failure

    result, name = _failed_preview(tmp_path)
    # Act
    _, failure = _preview_failure(
        result,
        name=name,
        content=SECTION_BODY,
        section_path="01_manuscript/contents/abstract.tex",
    )
    # Assert
    assert failure["reason"] == "latex-error"


def test_a_section_error_points_at_the_section_line_the_user_edits(tmp_path):
    # Arrange
    from scitex_writer._django.handlers.preview import _preview_failure

    result, name = _failed_preview(tmp_path)
    # Act
    diagnostics, _ = _preview_failure(
        result,
        name=name,
        content=SECTION_BODY,
        section_path="01_manuscript/contents/abstract.tex",
    )
    # Assert
    first = diagnostics["items"][0]
    assert (first["cause"], first["file"], first["line"]) == (
        "undefined-control-sequence",
        "01_manuscript/contents/abstract.tex",
        2,
    )


def test_a_timed_out_section_is_reported_as_a_timeout(tmp_path):
    # Arrange
    from scitex_writer._django.handlers.preview import _preview_failure

    result, name = _failed_preview(tmp_path, log="", exit_code=124)
    # Act
    _, failure = _preview_failure(
        result,
        name=name,
        content=SECTION_BODY,
        section_path="01_manuscript/contents/abstract.tex",
    )
    # Assert
    assert failure["reason"] == "timeout"


def test_no_failure_wording_blames_the_session(tmp_path):
    # Arrange
    from scitex_writer._django.handlers.preview import _preview_failure

    result, name = _failed_preview(tmp_path)
    # Act
    _, failure = _preview_failure(
        result,
        name=name,
        content=SECTION_BODY,
        section_path="01_manuscript/contents/abstract.tex",
    )
    # Assert
    assert "session" not in (failure["title"] + failure["next_step"]).lower()


def _has_latex_package(sty):
    import shutil
    import subprocess

    if shutil.which("latexmk") is None:
        return False
    try:
        proc = subprocess.run(
            ["kpsewhich", sty], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0 and bool(proc.stdout.strip())


_REQUIRES_LATEXMK = pytest.mark.skipif(
    not _has_latex_package("pagecolor.sty"),
    reason="latexmk or the pagecolor.sty TeX package not available",
)


def _new_project(root):
    section = root / "01_manuscript" / "contents" / "abstract.tex"
    section.parent.mkdir(parents=True)
    body = "\\begin{abstract}\nFrom \\vclaim{response_min} to \\vclaim{response_max}.\n\\end{abstract}\n"
    section.write_text(body)
    return section, body


@_REQUIRES_LATEXMK
def test_a_new_projects_section_with_claims_previews_on_first_open(tmp_path):
    # Arrange: a project whose claims have never been rendered (no full compile yet)
    section, body = _new_project(tmp_path)
    request = RequestFactory().post(
        "/api/preview",
        data=json.dumps(
            {"section_path": "01_manuscript/contents/abstract.tex", "content": body}
        ),
        content_type="application/json",
    )
    # Act
    response = handle_section_preview(request, ProjectState(tmp_path))
    # Assert
    assert json.loads(response.content)["success"] is True


@_REQUIRES_LATEXMK
def test_a_real_section_error_comes_back_located_in_the_section(tmp_path):
    # Arrange
    _new_project(tmp_path)
    body = "First line.\nSecond line uses \\undefinedmacro here.\n"
    request = RequestFactory().post(
        "/api/preview",
        data=json.dumps(
            {"section_path": "01_manuscript/contents/abstract.tex", "content": body}
        ),
        content_type="application/json",
    )
    # Act
    payload = json.loads(
        handle_section_preview(request, ProjectState(tmp_path)).content
    )
    # Assert
    first = payload["diagnostics"]["items"][0]
    assert (payload["failure"]["reason"], first["file"], first["line"]) == (
        "latex-error",
        "01_manuscript/contents/abstract.tex",
        2,
    )


# --- the cached preview follows the claim values ------------------------------

CLAIMS_RENDERED = "00_shared/claims_rendered.tex"


def _preview(root, body):
    request = RequestFactory().post(
        "/api/preview",
        data=json.dumps(
            {"section_path": "01_manuscript/contents/abstract.tex", "content": body}
        ),
        content_type="application/json",
    )
    return json.loads(handle_section_preview(request, ProjectState(root)).content)


def test_the_preview_key_changes_when_the_claim_values_change(tmp_path):
    # Arrange: seen on a new project, the first preview ran before the starter
    # run had rendered the values, and every later section compile of the
    # same text was served that cached [claim:<id>] PDF.
    from scitex_writer._django.handlers.preview import _preamble_fingerprint

    project = ProjectState(tmp_path)
    before = _preamble_fingerprint(project)
    (tmp_path / "00_shared").mkdir()
    (tmp_path / CLAIMS_RENDERED).write_text("% values of run 1\n")
    recorded = _preamble_fingerprint(project)
    (tmp_path / CLAIMS_RENDERED).write_text("% values of run 2\n")
    # Act
    rerun = _preamble_fingerprint(project)
    # Assert
    assert len({before, recorded, rerun}) == 3


@_REQUIRES_LATEXMK
def test_a_section_previewed_before_its_values_existed_is_recompiled_after(tmp_path):
    # Arrange
    _section, body = _new_project(tmp_path)
    first = _preview(tmp_path, body)
    (tmp_path / "00_shared").mkdir()
    (tmp_path / CLAIMS_RENDERED).write_text(
        "\\providecommand{\\vclaim}[2][nature]{value-\\detokenize{#2}}\n"
    )
    # Act
    second = _preview(tmp_path, body)
    again = _preview(tmp_path, body)
    # Assert
    assert (
        first["success"],
        second["cached"],
        second["preview_id"] != first["preview_id"],
        again["cached"],
        again["preview_id"] == second["preview_id"],
    ) == (True, False, True, True, True)


@_REQUIRES_LATEXMK
@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="pdftotext is needed")
def test_editing_a_nested_preamble_input_refreshes_the_preview(tmp_path):
    # Arrange
    section, _ = _new_project(tmp_path)
    body = r"Recorded value: \stxTestRecordedValue{}."
    section.write_text(body)
    (section.parents[1] / "base.tex").write_text(
        "\\documentclass{article}\n"
        "\\input{./00_shared/group/preview.tex}\n"
        "\\begin{document}\n\\end{document}\n"
    )
    settings = tmp_path / "00_shared/group/preview.tex"
    settings.parent.mkdir(parents=True)
    settings.write_text(r"\newcommand{\stxTestRecordedValue}{BeforeValue}")
    first = _preview(tmp_path, body)
    settings.write_text(r"\newcommand{\stxTestRecordedValue}{AfterValue}")

    # Act
    second = _preview(tmp_path, body)

    # Assert
    pdf = tmp_path / ".preview" / f"section-{second['preview_id']}.pdf"
    printed = subprocess.check_output(
        ["pdftotext", str(pdf), "-"], text=True, timeout=10
    )
    assert (second["preview_id"] != first["preview_id"], "AfterValue" in printed) == (
        True,
        True,
    )


# --- Japanese, and the title and the authors ----------------------------------

_REQUIRES_XELATEX = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("latexmk", "xelatex", "yq")),
    reason="latexmk, xelatex and yq are needed",
)
TITLE = "\\newcommand{\\scitexmanuscripttitle}{%\n焼結の研究\n}\n\\title{\\scitexmanuscripttitle}\n"
AUTHORS = "\\author[1]{山田 太郎}\n\\address[1]{Tokyo}\n"


def _preview_of(root, path, content):
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content, encoding="utf-8")
    request = RequestFactory().post(
        "/api/preview",
        data=json.dumps({"section_path": path, "content": content}),
        content_type="application/json",
    )
    return handle_section_preview(request, ProjectState(root))


@_REQUIRES_XELATEX
@pytest.mark.parametrize(
    "body", ["粉末を焼結した。", "We sintered it (焼結) at 800 K."]
)
def test_a_section_in_japanese_previews(tmp_path, body):
    # Arrange
    path = "01_manuscript/contents/introduction.tex"
    # Act
    response = _preview_of(tmp_path, path, body)
    # Assert
    assert json.loads(response.content)["success"] is True


@_REQUIRES_XELATEX
def test_an_error_behind_a_japanese_line_names_the_right_line(tmp_path):
    # Arrange
    path = "01_manuscript/contents/introduction.tex"
    body = "粉末を\n焼結した。\nA \\undefinedmacro here.\n"
    # Act
    payload = json.loads(_preview_of(tmp_path, path, body).content)
    # Assert
    assert payload["diagnostics"]["items"][0]["line"] == 3


@_REQUIRES_XELATEX
@pytest.mark.parametrize(
    ("path", "content"),
    [("00_shared/title.tex", TITLE), ("00_shared/authors.tex", AUTHORS)],
)
def test_the_title_and_the_authors_preview(tmp_path, path, content):
    # Arrange
    base = tmp_path / "01_manuscript" / "base.tex"
    base.parent.mkdir(parents=True)
    base.write_text("\\documentclass{elsarticle}\n\\begin{document}\n\\end{document}\n")
    # Act
    response = _preview_of(tmp_path, path, content)
    # Assert
    assert json.loads(response.content)["success"] is True


@_REQUIRES_XELATEX
def test_title_preview_refreshes_when_a_figure_in_the_authors_changes(tmp_path):
    # Arrange
    from PIL import Image

    shared = tmp_path / "00_shared"
    shared.mkdir()
    title = r"\documentclass{article}\usepackage{graphicx}\begin{document}Example"
    (shared / "authors.tex").write_text(r"\includegraphics{picture.png}\end{document}")
    picture = tmp_path / "picture.png"
    Image.new("RGB", (12, 12), "red").save(picture)
    first = json.loads(_preview_of(tmp_path, "00_shared/title.tex", title).content)

    # Act
    Image.new("RGB", (24, 24), "blue").save(picture)
    updated = json.loads(_preview_of(tmp_path, "00_shared/title.tex", title).content)
    unchanged = json.loads(_preview_of(tmp_path, "00_shared/title.tex", title).content)

    # Assert
    assert (
        first["success"],
        updated["success"],
        unchanged["success"],
        updated["preview_id"] != first["preview_id"],
        updated["cached"],
        unchanged["preview_id"] == updated["preview_id"],
        unchanged["cached"],
    ) == (True, True, True, True, False, True, True)


@_REQUIRES_XELATEX
def test_figure_change_before_staging_does_not_publish_a_preview(tmp_path):
    # Arrange
    from PIL import Image

    from scitex_writer import compile as writer_compile
    from scitex_writer._compile.content import project_picture_digests

    body = (
        r"\documentclass{article}\usepackage{graphicx}\begin{document}"
        r"\includegraphics{picture.png}\end{document}"
    )
    project_dir = str(tmp_path)
    picture = tmp_path / "picture.png"
    Image.new("RGB", (12, 12), "red").save(picture)
    expected_pictures = project_picture_digests(body, project_dir)

    # Act
    Image.new("RGB", (24, 24), "blue").save(picture)
    result = writer_compile.content(
        body,
        project_dir=project_dir,
        name="section-previous",
        expected_project_pictures=expected_pictures,
    )

    # Assert
    assert (
        result.success,
        "figure changed" in (result.message or ""),
        (tmp_path / ".preview" / "section-previous.pdf").exists(),
    ) == (False, True, False)
