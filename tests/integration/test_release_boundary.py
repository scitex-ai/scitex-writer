"""Keep the hosted publication jobs behind the inspected-file checks."""

from pathlib import Path

import yaml


WORKFLOW = (
    Path(__file__).resolve().parents[2]
    / ".github/workflows/pypi-publish-and-github-release-on-tag.yml"
)


def test_release_jobs_use_github_hosted_runners():
    jobs = yaml.safe_load(WORKFLOW.read_text())["jobs"]

    assert {job["runs-on"] for job in jobs.values()} == {"ubuntu-24.04"}


def test_release_jobs_require_proof_inspection_and_install_before_upload():
    jobs = yaml.safe_load(WORKFLOW.read_text())["jobs"]

    assert {name: job.get("needs") for name, job in jobs.items()} == {
        "prove": None,
        "build": "prove",
        "inspect": "build",
        "install": ["build", "inspect"],
        "publish": ["prove", "build", "inspect", "install"],
        "github-release": ["prove", "build", "inspect", "publish"],
    }


def test_pypi_job_verifies_the_inspected_files_and_tag_before_upload():
    release = yaml.safe_load(WORKFLOW.read_text())
    publish = release["jobs"]["publish"]
    fetch, verify, upload = publish["steps"]

    assert (
        release["permissions"],
        publish["environment"]["name"],
        publish["permissions"],
        fetch["with"]["artifact-ids"],
        verify["env"]["SUMS"],
        verify["env"]["COMMIT"],
        'test "$(cd dist && sha256sum -- *)" = "$SUMS"' in verify["run"],
        'test "$(gh api "repos/$GITHUB_REPOSITORY/commits/refs/tags/$TAG" --jq .sha)" = "$COMMIT"'
        in verify["run"],
        upload["uses"].split("@", 1)[0],
        upload["with"]["packages-dir"],
    ) == (
        {},
        "pypi",
        {"contents": "read", "id-token": "write"},
        "${{ needs.build.outputs.artifact }}",
        "${{ needs.inspect.outputs.sums }}",
        "${{ needs.prove.outputs.commit }}",
        True,
        True,
        "pypa/gh-action-pypi-publish",
        "dist/",
    )
