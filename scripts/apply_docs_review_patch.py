"""Apply the CI-built offline docs patch of a pull request to its branch.

WHY. Every version bump changes the version string printed in the vendored
offline docs (``src/scitex_writer/_sphinx_html``). The ``vendor`` check of
the ``vendor-sphinx-html`` workflow rebuilds them from the pull request's head
and fails while they differ, uploading the difference as a review artifact
(``bundle.patch`` + ``manifest.json``, see ``prepare_docs_update.py``). The
workflow never pushes; the patch reaches the branch through a normal commit.
This script is that step, so a release does not need it done by hand:

    python scripts/apply_docs_review_patch.py --pr 621          # apply + commit
    python scripts/apply_docs_review_patch.py --pr 621 --dry-run

It waits for the ``vendor`` run of the checked-out commit (which must be the
pull request's head, with a clean tree), downloads its artifact, and refuses
the patch unless the manifest names this commit, its SHA-256 matches, and it
touches nothing outside the docs bundle. It prints every changed line that is
more than a version-string change, so a reviewer sees real content changes.
Then ``git apply --index`` and one commit; push it as usual.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BUNDLE = "src/scitex_writer/_sphinx_html/"
WORKFLOW = "vendor-sphinx-html.yml"
_DIFF_PATH = re.compile(r"^diff --git a/(\S+) b/(\S+)$", re.MULTILINE)
#: A version string, or Sphinx's cache-busting hash of a static file whose
#: content carries the version (``documentation_options.js?v=<hash>``).
_VERSION = re.compile(r"\d+\.\d+\.\d+(?:[.-]?\w+)?|\?v=[0-9a-f]{8}\b")


def run(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(
        list(args), cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


def patch_paths(patch: str) -> list[str]:
    """Every path a git patch touches (both sides of each ``diff --git``)."""
    return sorted({p for pair in _DIFF_PATH.findall(patch) for p in pair})


def paths_outside_bundle(patch: str) -> list[str]:
    """Paths the patch touches outside the offline docs bundle."""
    return [p for p in patch_paths(patch) if not p.startswith(BUNDLE)]


def content_changes(patch: str) -> list[str]:
    """Changed lines that differ by more than their version strings.

    Removed and added lines are paired in order within each hunk; a pair that
    is equal once every ``X.Y.Z`` (and every ``?v=<hash>`` of a static file
    that carries it) is masked is a version bump and is dropped.
    """
    changes, removed, added = [], [], []

    def flush():
        for old, new in zip(removed, added):
            if _VERSION.sub("V", old) != _VERSION.sub("V", new):
                changes.extend([f"-{old}", f"+{new}"])
        changes.extend(f"-{line}" for line in removed[len(added) :])
        changes.extend(f"+{line}" for line in added[len(removed) :])
        removed.clear()
        added.clear()

    for line in patch.splitlines():
        if line.startswith("-") and not line.startswith("---"):
            removed.append(line[1:])
        elif line.startswith("+") and not line.startswith("+++"):
            added.append(line[1:])
        else:
            flush()
    flush()
    return changes


def check_patch(patch: bytes, manifest: dict, head: str) -> str:
    """The patch text, or SystemExit naming why it must not be applied."""
    if manifest.get("base_commit") != head:
        raise SystemExit(
            f"artifact was built for {manifest.get('base_commit')}, not {head}"
        )
    if hashlib.sha256(patch).hexdigest() != manifest.get("patch_sha256"):
        raise SystemExit("bundle.patch does not match the manifest's SHA-256")
    text = patch.decode("utf-8")
    outside = paths_outside_bundle(text)
    if outside:
        raise SystemExit(f"patch touches files outside {BUNDLE}: {outside}")
    return text


def vendor_run(repo: str, head: str, timeout_s: int) -> dict:
    """The completed vendor-sphinx-html run of ``head`` (waits for it)."""
    deadline = time.monotonic() + timeout_s
    while True:
        runs = json.loads(
            run(
                "gh",
                "run",
                "list",
                "--repo",
                repo,
                "--workflow",
                WORKFLOW,
                "--commit",
                head,
                "--json",
                "databaseId,status,conclusion",
            )  # fmt: skip
        )
        done = [r for r in runs if r["status"] == "completed"]
        if done:
            return done[0]
        if time.monotonic() > deadline:
            raise SystemExit(f"no completed {WORKFLOW} run for {head} yet")
        time.sleep(15)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pr", required=True, help="pull request number")
    parser.add_argument("--repo", default="scitex-ai/scitex-writer")
    parser.add_argument("--timeout", type=int, default=1_800, help="seconds")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]

    if run("git", "status", "--porcelain", cwd=root).strip():
        raise SystemExit("commit or stash your changes first (dirty checkout)")
    head = run("git", "rev-parse", "HEAD", cwd=root).strip()
    pr_head = run(
        "gh", "pr", "view", args.pr, "--repo", args.repo,
        "--json", "headRefOid", "--jq", ".headRefOid",
    ).strip()  # fmt: skip
    if pr_head != head:
        raise SystemExit(f"checkout is at {head}, PR #{args.pr} head is {pr_head}")

    found = vendor_run(args.repo, head, args.timeout)
    if found["conclusion"] == "success":
        print("vendor check passed: the offline docs are already current")
        return 0
    with tempfile.TemporaryDirectory(prefix="writer-docs-review-") as tmp:
        run(
            "gh", "run", "download", str(found["databaseId"]), "--repo", args.repo,
            "--name", f"writer-offline-docs-review-{head}", "--dir", tmp,
        )  # fmt: skip
        manifest = json.loads((Path(tmp) / "manifest.json").read_text())
        patch = (Path(tmp) / "bundle.patch").read_bytes()
        text = check_patch(patch, manifest, head)
        version = manifest.get("source_version", "?")
        changes = content_changes(text)
        print(f"{len(patch_paths(text))} files under {BUNDLE}, version {version}")
        if changes:
            print("changed lines beyond the version string:")
            print("\n".join(changes))
        if args.dry_run:
            return 0
        patch_file = Path(tmp) / "bundle.patch"
        run("git", "apply", "--index", str(patch_file), cwd=root)
    run(
        "git", "commit", "-q", "-m",
        f"Offline docs carry version {version} (CI-built bundle)",
        cwd=root,
    )  # fmt: skip
    print(run("git", "log", "--oneline", "-1", cwd=root).strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())

# EOF
