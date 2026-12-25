"""``compile.sh all`` gives each document the container image of its own settings.

The real ``compile.sh`` starts the real beginning of each document's script, up
to the line that loads the settings; then the script writes down its image
instead of compiling.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
IMAGE = "SCITEX_WRITER_TEXLIVE_APPTAINER_SIF"
LOADS = 'config/load_config.sh" "$SCITEX_WRITER_DOC_TYPE"'

pytestmark = pytest.mark.skipif(shutil.which("yq") is None, reason="needs yq")


def _engine(folder: Path) -> Path:
    """The engine, whose documents end after loading their settings."""
    (folder / "scripts/shell").mkdir(parents=True)
    (folder / "config").mkdir()
    for name in ("compile.sh", "config/load_config.sh"):
        shutil.copy(ROOT / name, folder / name)
    for name in ("scripts/shell/modules", "scripts/python"):
        (folder / name).symlink_to(ROOT / name)
    for document in ("manuscript", "supplementary"):
        name = f"scripts/shell/compile_{document}.sh"
        start, found, _ = (ROOT / name).read_text().partition(LOADS)
        assert found, f"{name} loads its settings in another way"
        write = f'\necho "{document} ${IMAGE}" >>"$PROJECT_ROOT/images"\n'
        (folder / name).write_text(start + found + write)
    return folder


def _images(tmp_path: Path, **more) -> list:
    """Run ``compile.sh all``; the image each document had, in their order."""
    engine = _engine(tmp_path / "engine")
    project = tmp_path / "paper"
    (project / "config").mkdir(parents=True)
    (project / "01_manuscript/contents/wordcounts").mkdir(parents=True)
    (project / "01_manuscript/contents/wordcounts/figure_count.txt").write_text("0")
    for document in ("manuscript", "supplementary"):
        name = f"config/config_{document}.yaml"
        text = (ROOT / name).read_text()
        usual = "~/.scitex/writer/containers/texlive.sif"
        assert usual in text
        (project / name).write_text(text.replace(usual, f"/opt/{document}.sif"))
    dropped = ("BASH_ENV", "CONFIG_LOADED", "CONFIG_FILE", IMAGE)
    env = {k: v for k, v in os.environ.items() if k not in dropped}
    env.update(
        SCITEX_WRITER_ENGINE_ROOT=str(engine),
        SCITEX_WRITER_PROJECT_ROOT=str(project),
        PROJECT_ROOT=str(project),
        SCITEX_WRITER_LOG_DIR=str(project / "logs"),
        SCITEX_WRITER_CONFINE_LINKS="allow",
    )
    env.update(more)
    done = subprocess.run(
        ["bash", str(engine / "compile.sh"), "all"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]
    return (project / "images").read_text().splitlines()


def test_each_document_takes_the_image_of_its_own_settings(tmp_path):
    # Arrange
    expected = [
        "supplementary /opt/supplementary.sif",
        "manuscript /opt/manuscript.sif",
    ]
    # Act
    images = _images(tmp_path)
    # Assert
    assert images == expected


def test_an_image_of_the_person_is_taken_for_every_document(tmp_path):
    # Arrange
    mine = tmp_path / "mine.sif"
    mine.touch()
    # Act
    images = _images(tmp_path, **{IMAGE: str(mine)})
    # Assert
    assert images == [f"supplementary {mine}", f"manuscript {mine}"]
