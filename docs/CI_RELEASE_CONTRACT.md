# Writer CI and release contract

The normal contributor install is `python -m pip install -e '.[dev]'`.
It declares the build tool and Dev>=0.62.7 used by CI and the private
PostgreSQL helper. SDK>=0.3.17 and LivePaper>=0.2.20 are required for the
frontend build.

## Mandatory private PostgreSQL

Ordinary PR and nightly matrices use the existing shared `pre_test_command`
input to opt into the leaf `writer_ci_postgres` pytest plugin. Preparation only
exports the module path, pytest option, mandatory-store flag and an unreachable
initial test DSN; a disabled bootstrap cannot turn store tests into skips.
Database startup happens after the
normal dependency install. The plugin starts one controller-owned cluster
before root conftest reads its test DSN. Xdist workers inherit that same required
cluster. Pytest config cleanup closes it on completion or cancellation.

Developers with local PostgreSQL server tools can start an isolated test
cluster through `scitex_dev.store.testing.ephemeral_cluster_dsn()`:

```bash
python .github/ci/with-test-postgres.py -- python -m pytest tests -q
```

Each run uses a private temporary PostgreSQL data directory and a Unix socket
with TCP listening disabled. The helper clears inherited connection settings
and fails before starting pytest if the cluster cannot be created.

## Release identity and dependency gates

The GitHub-hosted release starts from a version tag on the first-parent
history of `main`. The project version and changelog entry must match the
tag. The workflow checks the merged pull request, its CLA and required
successful checks against the files being released.

Separate jobs build the wheel and source archive, inspect them for secrets
and validate their metadata, then install and import the inspected wheel.
The PyPI job verifies the archive checksums and tag again before publishing
through the protected `pypi` environment. The GitHub release uses the same
archives and the version's changelog entry. The frontend JavaScript source
maps are excluded from the source archive and wheel.

### PDF figure renderer notices

Writer declares pypdfium2 as a runtime dependency and does not bundle its
binaries. Retain the installed pypdfium2 distribution's entire
``.dist-info/licenses/`` directory when copying it into a release image or
redistributing its wheel. It contains the PDFium and bundled-component
notices alongside the pypdfium2 licence texts.

## Compile help and real compilation

Project-template global, document and recursive help read usage text before configuration,
initialization, log writes or dependency checks. Help works without yq, TeX,
project files or executable bits on delegated scripts. Actual compilation keeps
its fail-loud dependency checks, including a working Go yq.

External-network opt-ins, optional cross-package integrations and missing TeX
tools can still produce explicit skips in a local suite. A passing local run
must report those counts and the existing strict upstream citation-verification
xfail; it is not evidence that every optional integration was exercised.
