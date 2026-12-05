#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Which scholar library and project collection a Writer request reads.

Project-bibliography contract (scitex-writer <-> scitex-scholar):

* The **project bibliography** is Writer's ``00_shared/bib_files/`` directory.
  Compile merges every ``*.bib`` there into ``bibliography.bib``; entries the
  Cite panel adds are appended to ``bibliography.bib``.
* The **scholar project collection** is ``<library>/<project>/``: Scholar's
  Save (with a project selected) files ``<project>/<link> -> ../MASTER/<id>``
  under the user's library ``<user home>/.scitex/scholar/library``.
* Writer lists that collection in the Cite panel and, when a saved paper is
  cited, writes its BibTeX entry into ``bibliography.bib`` before inserting
  ``\\cite{key}``, so compile resolves it.

Hosted (hub) mode resolves the user home through the host capability
``SCITEX_USER_HOME_PROVIDER`` and the collection name from the authorized
project id (``owner/slug`` -> ``slug``). Standalone mode reads the
``00_shared/scholar/library`` link to the local home library and names the
collection after the project root directory. No path ever leaves the server.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from scitex_writer._ports import scholar as _scholar

from ._host_boundary import standalone


@dataclass(frozen=True)
class ScholarScope:
    """Server-side handles only; never serialize these paths to a client."""

    library_root: Optional[Path]
    project: Optional[str]
    user_scitex_dir: Optional[Path]
    hosted: bool

    def project_paper_ids(self) -> list[str]:
        if self.library_root is None or not self.project:
            return []
        return _scholar.project_paper_ids(self.library_root, self.project)


def resolve_scholar_scope(request, project) -> ScholarScope:
    """Resolve the library + collection for ``project`` as seen by ``request``."""
    if standalone():
        root = _scholar.scholar_library_root(project.project_dir)
        return ScholarScope(
            library_root=root,
            project=_standalone_project_name(project.project_dir),
            user_scitex_dir=None,
            hosted=False,
        )
    home = _host_user_home(request)
    access = getattr(request, "writer_project_access", None)
    slug = _slug_from_project_id(getattr(access, "id", "") or "")
    if home is None:
        return ScholarScope(None, slug, None, True)
    scitex_dir = home / ".scitex"
    library = (scitex_dir / "scholar" / "library").resolve()
    if not library.is_relative_to(home) or not library.is_dir():
        library = None
    return ScholarScope(library, slug, scitex_dir, True)


def _host_user_home(request) -> Optional[Path]:
    """The host's persistent user home, or None when it cannot be resolved."""
    from django.conf import settings
    from django.utils.module_loading import import_string

    provider = getattr(settings, "SCITEX_USER_HOME_PROVIDER", None)
    if not provider:
        return None
    if isinstance(provider, str):
        provider = import_string(provider)
    try:
        home = provider(request)
    except Exception:  # a provider refusal fails closed: no library
        return None
    if home is None or not Path(home).is_absolute():
        return None
    return Path(home).resolve()


def _slug_from_project_id(project_id: str) -> Optional[str]:
    """``owner/slug`` (SDK provider id) or ``slug`` -> the collection name."""
    slug = project_id.rsplit("/", 1)[-1] if project_id else ""
    return slug if _scholar.is_safe_component(slug) else None


def _standalone_project_name(workspace: Path) -> Optional[str]:
    """``<root>/.scitex/writer`` -> ``<root>`` name; a bare workspace -> its name."""
    workspace = Path(workspace)
    if workspace.name == "writer" and workspace.parent.name == ".scitex":
        name = workspace.parent.parent.name
    else:
        name = workspace.name
    return name if _scholar.is_safe_component(name) else None
