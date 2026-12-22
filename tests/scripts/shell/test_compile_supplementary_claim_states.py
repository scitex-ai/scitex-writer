"""The supplement refreshes the claim states before its sources are joined."""

from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[3]


def _position(script: str, needle: str) -> int:
    text = (_REPO_ROOT / "scripts/shell" / script).read_text()
    return text.index(needle)


@pytest.mark.parametrize("script", ["compile_supplementary.sh", "compile_manuscript.sh"])
def test_claim_states_are_rendered_before_the_figures_and_tables(script):
    # Arrange
    assets = _position(script, "run_python_pipeline.sh")
    # Act
    states = _position(script, "modules/render_clew.sh")
    # Assert
    assert states < assets


@pytest.mark.parametrize("script", ["compile_supplementary.sh", "compile_manuscript.sh"])
def test_claim_states_are_rendered_after_the_claim_values(script):
    # Arrange
    values = _position(script, "modules/render_claims.sh")
    # Act
    states = _position(script, "modules/render_clew.sh")
    # Assert
    assert states > values
