# Review packaged documentation updates

Run these contributor commands from the checkout root. Return to the
[README build overview](../README.md#mounted-editor-and-frontend-builds).

Refresh the packaged offline documentation separately with Python 3.11+ and
this checkout installed with its docs dependencies:

```bash
python -m pip install -e '.[docs,dev]'
python scripts/build_docs.py --receipt /tmp/writer-offline-docs.json
```

The `vendor-sphinx-html` workflow uses Python 3.11 and prepares a review artifact
on relevant pull requests and `develop` pushes. It has read-only repository
access: it cannot commit or push generated files to protected branches.

A copy that differs from the source fails the check on pull requests and on runs
started by hand. On a push to `develop` it is only a notice: that push cannot be
corrected any more. Every version bump changes `pyproject.toml` and so runs the
strict check, which means a release needs a current copy; refresh it with
`scripts/apply_docs_review_patch.py` on the release pull request.

To prepare the same proposal, start from clean, committed source and a new or
empty output directory outside the checkout. The command runs the strict build
itself; it is separate from the local preview command above:

```bash
python scripts/prepare_docs_update.py --output /tmp/writer-docs-review
```

The [CLI admission tests](../tests/integration/test_writer_docs_review_admission.py)
check checkout-local, symlink and nonempty output refusals while preserving
existing evidence and caller staging.

The artifact contains `bundle.patch`, `summary.txt`, a build receipt and a
manifest binding the patch to its source commit, Python and docs-tool versions.
It includes new binary assets and deletions without staging the caller's index.
Before writing the patch, summary or manifest, the helper checks that the
isolated Git index contains exactly the receipt's files and content bytes.
Ignored generated files or Git attributes/filters that change those bytes cause
refusal. Existing Git policies and the caller's staging are preserved. The
[owning Git tests](../tests/integration/test_writer_docs_review_staging.py) cover
line-ending normalization, ignored additions and binary CRLF preservation.
[Local clean-filter tests](../tests/integration/test_writer_docs_review_filters.py)
also check byte-changing refusal and byte-preserving patch replay, including
filenames with spaces and Unicode.
The patch sets standard `a/` and `b/` path prefixes so plain `git apply` works
even with local `diff.noprefix=true`; the repository setting is preserved.
[The prefix replay test](../tests/integration/test_writer_docs_review_prefixes.py)
checks modified, new binary and deleted documentation files.
Patch output also disables ANSI coloring, so local `color.ui=always` or
`color.diff=always` keeps producing a plain-apply artifact without changing
those settings. [Color replay tests](../tests/integration/test_writer_docs_review_indicators.py)
check both settings against the receipt and unchanged caller state.
Patch generation fixes unified context at three lines and uses Git’s built-in
diff renderer; the summary also bypasses external diff helpers. Local
`diff.context` and `diff.external` settings remain unchanged.
[Configured diff replay tests](../tests/integration/test_writer_docs_review_config.py)
check zero-context settings, plain apply, and an uninvoked owned external helper.
Patch and summary generation also disable text conversion. A configured
`diff.<driver>.textconv` can hide byte changes from human previews; its command
and the matching attributes remain unchanged.
[The text-conversion test](../tests/integration/test_writer_docs_review_textconv.py)
checks raw-byte replay and an uninvoked owned converter.
Check the source commit and patch hash in the manifest, review the changed paths
and contents, and use an isolated branch at that source commit:

```bash
git apply --check /tmp/writer-docs-review/bundle.patch
git apply /tmp/writer-docs-review/bundle.patch
git diff -- src/scitex_writer/_sphinx_html
```

For a release pull request (the version bump changes the version string in
every page), one command does these steps on the checked-out release branch.
It waits for the PR's `vendor` run, downloads its artifact, refuses a patch
built for another commit, a patch that does not match the manifest's SHA-256,
or one that touches files outside the bundle. It prints every changed line
beyond the version string, then applies the patch and commits it:

```bash
python scripts/apply_docs_review_patch.py --pr <number> --dry-run   # inspect
python scripts/apply_docs_review_patch.py --pr <number>             # apply + commit
git push
```

[Its tests](../tests/integration/test_writer_docs_review_apply.py) pin the
refusals and the version-only detection.

Submit the reviewed result through a normal pull request. CI uploads the
candidate before failing when regenerated docs differ from committed source;
an uploaded artifact or successful build alone is not reviewed delivery or
whole-guide content acceptance. Use the recorded Python/tool versions when
comparing a regeneration, and keep earlier failed artifacts for diagnosis.


The docs build refuses a mismatched installed Writer version, keeps strict
Sphinx warnings enabled and checks the generated version before replacing the
packaged HTML. Its receipt binds the generated files; this is separate from
reviewing guide contents or deployment.
The builder also refuses a symlinked bundle destination. The
[existing version-refusal test](../tests/integration/test_writer_bundled_docs.py)
and [destination-admission test](../tests/integration/test_writer_docs_build_admission.py)
check that early refusals preserve existing files; they do not qualify a
successful docs build or publication.

Source and existing controls: [strict builder](../scripts/build_docs.py),
[review helper](../scripts/prepare_docs_update.py),
[read-only workflow](../.github/workflows/vendor-sphinx-html.yml), and
[artifact replay tests](../tests/integration/test_writer_docs_review_artifact.py).
