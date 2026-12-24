"""A stale offline copy stops a pull request and a run by hand; a push to develop only gets a notice."""

import os
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/vendor-sphinx-html.yml"
PAGE = "src/scitex_writer/_sphinx_html/index.html"


def _gate() -> str:
    """The workflow's last step, as the runner executes it."""
    steps = yaml.safe_load(WORKFLOW.read_text())["jobs"]["vendor"]["steps"]
    return steps[-1]["run"]


def _run_gate(folder: Path, event: str, page: str) -> subprocess.CompletedProcess:
    """Run the step in a repository whose committed page is "old" and whose built page is *page*."""
    env = {**os.environ, "GITHUB_EVENT_NAME": event}
    target = folder / PAGE
    target.parent.mkdir(parents=True)
    target.write_text("old")
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.org"]
    for command in (["init", "-q"], ["add", "."], [*identity, "commit", "-qm", "copy"]):
        subprocess.run(["git", *command], cwd=folder, check=True, env=env)
    target.write_text(page)
    return subprocess.run(
        ["bash", "-e", "-c", _gate()], cwd=folder, env=env, capture_output=True, text=True
    )


@pytest.mark.parametrize("event", ["pull_request", "workflow_dispatch"])
def test_stale_copy_fails_where_somebody_can_act_on_it(tmp_path, event):
    # Arrange
    page = "new"
    # Act
    result = _run_gate(tmp_path, event, page)
    # Assert
    assert (result.returncode, "::error::" in result.stdout) == (1, True)


def test_stale_copy_is_only_a_notice_on_a_push(tmp_path):
    # Arrange
    page = "new"
    # Act
    result = _run_gate(tmp_path, "push", page)
    # Assert
    assert (result.returncode, "::notice::" in result.stdout) == (0, True)


@pytest.mark.parametrize("event", ["pull_request", "workflow_dispatch", "push"])
def test_current_copy_passes_silently(tmp_path, event):
    # Arrange
    page = "old"
    # Act
    result = _run_gate(tmp_path, event, page)
    # Assert
    assert (result.returncode, result.stdout) == (0, "")
