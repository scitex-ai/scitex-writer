"""The .bib files are merged before anything reads the merged file."""

from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts/shell"


@pytest.mark.parametrize(
    "script",
    ["compile_manuscript.sh", "compile_supplementary.sh", "compile_revision.sh"],
)
def test_the_bibliography_is_merged_before_the_checks(script):
    # Arrange: a reference added since the last build was reported as missing
    text = (_SCRIPTS / script).read_text()
    # Act
    merge = text.index("modules/merge_bibliographies.sh")
    # Assert
    assert merge < text.index("modules/run_provenance_checks.sh")
