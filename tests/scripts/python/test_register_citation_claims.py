#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: scripts/python/register_citation_claims.py
#
# A citation is its own kind of claim: the compile registers one per cited
# entry in Clew, which checks it against the work its DOI names. The fixtures
# are a tiny project: a bib with a resolvable DOI, an entry without a DOI and a
# mismatched one, and a JSON DOI snapshot standing in for an offline corpus.
#
# No mocks: a real scitex-clew store on the throwaway schema (clew_store), the
# real snapshot resolver, real files.

import json
import os
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from register_citation_claims import (  # noqa: E402
    bibliographies,
    cited_keys,
    document_sources,
    main,
)

BIB = r"""
@article{good2013,
  author = {Kucsko, G. and Maurer, P. C.},
  title = {Nanometre-scale thermometry in a living cell},
  journal = {Nature}, year = {2013}, doi = {10.1038/nature12373},
}
@misc{nodoi2020, author = {Doe, Jane}, title = {A report without an identifier}, year = {2020}}
@article{wrong2013,
  author = {Smith, John}, title = {An entirely different title},
  year = {2013}, doi = {10.1038/nature12373},
}
"""

SNAPSHOT = {
    "10.1038/nature12373": {
        "title": "Nanometre-scale thermometry in a living cell",
        "authors": ["G. Kucsko", "P. C. Maurer"],
        "year": 2013,
    }
}


@pytest.fixture
def project(tmp_path):
    """A writer project citing three entries from its bibliography."""
    (tmp_path / ".git").mkdir()
    contents = tmp_path / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "introduction.tex").write_text(
        "Thermometry \\cite{good2013}.\n"
        "% \\cite{commented2000}\n"
        "Reports \\citep[see][]{nodoi2020, good2013} and \\cite{wrong2013}.\n",
        encoding="utf-8",
    )
    (contents / "bibliography.tex").write_text(
        "\\bibliography{../../00_shared/bib_files/refs}\n", encoding="utf-8"
    )
    bibs = tmp_path / "00_shared" / "bib_files"
    bibs.mkdir(parents=True)
    (bibs / "refs.bib").write_text(BIB, encoding="utf-8")
    snapshot = tmp_path / "doi-snapshot.json"
    snapshot.write_text(json.dumps(SNAPSHOT), encoding="utf-8")
    return tmp_path


class _Env:
    """Set environment variables for one test; restore them afterwards."""

    def __init__(self):
        self._saved = {}

    def set(self, name, value):
        self._saved.setdefault(name, os.environ.get(name))
        os.environ[name] = value

    def unset(self, name):
        self._saved.setdefault(name, os.environ.get(name))
        os.environ.pop(name, None)

    def restore(self):
        for name, value in self._saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


@pytest.fixture
def env():
    handle = _Env()
    yield handle
    handle.restore()


@pytest.fixture
def snapshot_resolver(project, env):
    env.set("SCITEX_CLEW_CITATION_RESOLVER", str(project / "doi-snapshot.json"))
    env.set("SCITEX_CLEW_AUTO_EXPORT_CLAIMS", "0")
    before = Path.cwd()
    os.chdir(project)
    try:
        yield project
    finally:
        os.chdir(before)


def test_cited_keys_are_in_reading_order_without_comments(project):
    # Arrange
    tex = project / "01_manuscript" / "contents" / "introduction.tex"
    # Act
    keys = [entry["key"] for entry in cited_keys([tex])]
    # Assert
    assert keys == ["good2013", "nodoi2020", "wrong2013"]


def test_cited_key_records_the_line_of_its_first_citation(project):
    # Arrange
    tex = project / "01_manuscript" / "contents" / "introduction.tex"
    # Act
    lines = {entry["key"]: entry["line_number"] for entry in cited_keys([tex])}
    # Assert
    assert lines == {"good2013": 1, "nodoi2020": 3, "wrong2013": 3}


def test_bibliographies_include_the_bib_sources(project):
    # Arrange
    sources = document_sources(project, project / "01_manuscript" / "manuscript.tex")
    # Act
    bibs = [b.name for b in bibliographies(project, sources)]
    # Assert
    assert bibs == ["refs.bib"]


def test_document_sources_skip_other_documents(project):
    # Arrange
    other = project / "02_supplementary" / "contents"
    other.mkdir(parents=True)
    (other / "s.tex").write_text("\\cite{supponly}\n", encoding="utf-8")
    # Act
    sources = document_sources(project, project / "01_manuscript" / "manuscript.tex")
    # Assert
    assert all("02_supplementary" not in str(p) for p in sources)


@pytest.mark.usefixtures("clew_store")
def test_compile_registers_one_citation_claim_per_cited_entry(snapshot_resolver):
    # Arrange
    import scitex_clew as clew

    project = snapshot_resolver
    # Act
    main(
        [str(project), "--document", str(project / "01_manuscript" / "manuscript.tex")]
    )
    states = {c.cite_key: c.check["group"] for c in clew.list_citations()}
    # Assert
    assert states == {
        "good2013": "verified",
        "nodoi2020": "suspect",
        "wrong2013": "failed",
    }


@pytest.mark.usefixtures("clew_store")
def test_rendered_tex_carries_the_citation_line(snapshot_resolver, tmp_path):
    # Arrange
    import scitex_clew as clew

    project = snapshot_resolver
    main(
        [str(project), "--document", str(project / "01_manuscript" / "manuscript.tex")]
    )
    # Act
    out = clew.export_manuscript_tex(path=tmp_path / "clew_rendered.tex")
    text = Path(out).read_text(encoding="utf-8")
    # Assert
    assert (
        "\\def\\clewCitationSummary{3 citations, 2 checked against their source; 1 failed}"
        in text
    )


@pytest.mark.usefixtures("clew_store")
def test_a_compile_asks_no_web_service_unless_told_to(snapshot_resolver, env):
    # Arrange
    env.unset("SCITEX_CLEW_CITATION_RESOLVER")
    # Act
    main([str(snapshot_resolver)])
    # Assert
    assert os.environ["SCITEX_CLEW_CITATION_RESOLVER"] == "offline"


def test_no_store_skips_without_failing(project, env):
    # Arrange
    env.set("SCITEX_WRITER_CLAIMS_STORE", "unavailable")
    # Act
    code = main([str(project)])
    # Assert
    assert code == 0


# EOF
