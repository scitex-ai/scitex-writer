"""The shell figure module writes project-relative image paths for every engine.

WHY THIS FILE EXISTS. Before 2.46.1, ``compile_figure_tex_files`` switched to
ABSOLUTE image paths when the engine was tectonic, so a compile wrote
``\\includegraphics{/home/<user>/<checkout>/01_manuscript/...}`` into the
tracked, flattened ``manuscript.tex``: the author's home directory leaked into
committed output, and the file broke on any other checkout. Measured on a real
paper compiled by a host interpreter that still had writer 2.45.3. Tectonic now
resolves the relative path through ``-Z search-path`` (engines/compile_tectonic.sh).

These run the real module from a project directory, with ``jpg_dir`` as the
project config writes it (``./01_manuscript/...``), once per engine selector.
"""

import subprocess
from pathlib import Path

import pytest

_MODULES = (
    Path(__file__).resolve().parents[4]
    / "scripts/shell/modules/process_figures_modules"
)
_JPG_REL = "./01_manuscript/contents/figures/caption_and_media/jpg_for_compilation"
_ENGINE_ENVS = {
    "default": {},
    "pdflatex": {"SCITEX_WRITER_ENGINE": "pdflatex"},
    "tectonic": {"SCITEX_WRITER_ENGINE": "tectonic"},
    "tectonic-selected": {"SCITEX_WRITER_SELECTED_ENGINE": "tectonic"},
}


def _includegraphics_target(tmp_path: Path, engine_env: dict) -> str:
    project = tmp_path / "paper"
    compiled = project / "01_manuscript/contents/figures/compiled"
    cam = project / "01_manuscript/contents/figures/caption_and_media"
    jpg = project / _JPG_REL
    for directory in (compiled, cam, jpg):
        directory.mkdir(parents=True, exist_ok=True)
    (compiled / "01_example.tex").write_text("% fig\n")
    (cam / "01_example.tex").write_text("\\caption{\\textbf{T}\\\\desc}\n")
    (jpg / "01_example.jpg").write_bytes(b"\xff\xd8\xff\xe0")
    exports = {
        "SCITEX_WRITER_FIGURE_COMPILED_DIR": "./01_manuscript/contents/figures/compiled",
        "SCITEX_WRITER_FIGURE_COMPILED_FILE": "./01_manuscript/contents/figures/compiled/FINAL.tex",
        "SCITEX_WRITER_FIGURE_CAPTION_MEDIA_DIR": "./01_manuscript/contents/figures/caption_and_media",
        "SCITEX_WRITER_FIGURE_JPG_DIR": _JPG_REL,
        **engine_env,
    }
    script = "".join(f'export {k}="{v}";' for k, v in exports.items()) + (
        f"source '{_MODULES}/00_common.src';"
        f"source '{_MODULES}/04_compilation.src';"
        "compile_figure_tex_files"
    )
    subprocess.run(
        ["bash", "-c", script], cwd=project, capture_output=True, text=True, check=True
    )
    final = (compiled / "FINAL.tex").read_text()
    [line] = [ln for ln in final.splitlines() if "\\includegraphics" in ln]
    return line.rsplit("{", 1)[1].rstrip("}")


@pytest.mark.parametrize("engine", sorted(_ENGINE_ENVS))
def test_image_path_is_the_project_relative_config_path(tmp_path, engine):
    # Arrange
    engine_env = _ENGINE_ENVS[engine]
    # Act
    target = _includegraphics_target(tmp_path, engine_env)
    # Assert
    assert target == f"{_JPG_REL}/01_example.jpg"


@pytest.mark.parametrize("engine", sorted(_ENGINE_ENVS))
def test_image_path_never_names_the_checkout(tmp_path, engine):
    # Arrange
    engine_env = _ENGINE_ENVS[engine]
    # Act
    target = _includegraphics_target(tmp_path, engine_env)
    # Assert
    assert str(tmp_path) not in target
