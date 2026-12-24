#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_confine.py

"""One place that says how TeX is run and which files a compile may name.

Every compile entry point of this package (the snippet/section preview, the
script-driven manuscript / supplementary / revision compiles, the compile pool,
the Python latexmk helper) builds its TeX environment and its engine flags here,
and asks here whether a source names a file outside the project. There is no
second copy of these rules: a caller that needs them imports this module.

What a compile is allowed to do:

* read and write below its working directory and its output directory only
  (``openin_any=p`` / ``openout_any=p``; kpathsea then refuses absolute paths
  outside ``TEXMFOUTPUT``, any ``..`` component and dot files);
* run no external program (``shell_escape=f`` and ``-no-shell-escape``), and
  load no ``latexmkrc`` from the project or the home directory (``-norc``);
* see only the environment it needs.

kpathsea compares names, not inodes, so a symbolic link inside the working
directory still leads wherever it points, and the engine's own readers (the
flattener inlines ``\\input`` files itself) open whatever a source names.
:func:`escaping_paths` closes that: it refuses a source that names an existing
path outside the confinement root in ``\\input`` and its relatives, and, where
links are refused (:func:`links_refused`), a tree that holds a link to one.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Iterable, Mapping, Optional, Union

PathLike = Union[str, os.PathLike]

__all__ = [
    "CLAIM_SOURCES_ENV",
    "CONFINE_LINKS_ENV",
    "CONFINE_ROOT_ENV",
    "ENGINE_ENV_PASSTHROUGH_ENV",
    "InputPathRefused",
    "LATEXMK_CONFINED_FLAGS",
    "NO_SHELL_ESCAPE_FLAG",
    "TEX_CONFINEMENT",
    "allowed_roots",
    "confinement_root",
    "engine_base_env",
    "escaping_paths",
    "links_refused",
    "outside_target",
    "refuse_escaping_paths",
    "sources_confined",
    "tex_env",
]

#: kpathsea / web2c settings every TeX process of a compile runs with.
TEX_CONFINEMENT: Mapping[str, str] = {
    "openin_any": "p",
    "openout_any": "p",
    "shell_escape": "f",
}

NO_SHELL_ESCAPE_FLAG = "-no-shell-escape"

#: latexmk flags of a confined run: no rc file from the project, the home
#: directory or the system, and no shell escape.
LATEXMK_CONFINED_FLAGS = ("-norc", NO_SHELL_ESCAPE_FLAG)

#: A deployment may name the directory a compile is confined to (an absolute
#: path). Without it the root is derived from the layout; see
#: :func:`confinement_root`.
CONFINE_ROOT_ENV = "SCITEX_WRITER_CONFINE_ROOT"

#: ``refuse`` or ``allow``: whether a link leading outside the root refuses
#: the compile. See :func:`links_refused` for the default.
CONFINE_LINKS_ENV = "SCITEX_WRITER_CONFINE_LINKS"

#: ``own`` or ``refuse``: whether the engine takes the one link the standalone
#: editor makes. Set by :func:`engine_base_env`; see :func:`library_link_taken`.
LIBRARY_LINK_ENV = "SCITEX_WRITER_LIBRARY_LINK"

#: Where that link is (in the workspace) and where it points (from the home).
_LIBRARY_LINK = Path("00_shared", "scholar", "library")
_LIBRARY = Path(".scitex", "scholar", "library")

#: ``project`` or ``any``: which files a claim may name as its source. See
#: :func:`sources_confined`.
CLAIM_SOURCES_ENV = "SCITEX_WRITER_CLAIM_SOURCES"

#: Comma-separated names of extra environment variables the script engine may
#: inherit (e.g. a site's module or proxy variables).
ENGINE_ENV_PASSTHROUGH_ENV = "SCITEX_WRITER_ENGINE_ENV_PASSTHROUGH"

# Names the script engine inherits from the caller. The engine is a shell
# pipeline with Python steps (figures, tables, claims), so it needs more than
# TeX does; it still gets a list, never the caller's whole environment.
_ENGINE_ENV_NAMES = frozenset(
    {
        "PATH",
        "HOME",
        "USER",
        "LOGNAME",
        "SHELL",
        "TERM",
        "TMPDIR",
        "TZ",
        "LANG",
        "LANGUAGE",
        "PYTHONPATH",
        "PYTHONUNBUFFERED",
        "VIRTUAL_ENV",
        "SCITEX_DIR",
        "PGUSER",
        "PGPASSFILE",
        "PGHOST",
        "PGPORT",
        "PGDATABASE",
        "MODULEPATH",
        "MODULESHOME",
        "LD_LIBRARY_PATH",
    }
)
_ENGINE_ENV_PREFIXES = (
    "LC_",
    "SCITEX_WRITER_",
    "SCITEX_CLEW_",
    "SCITEX_STORE_",
    "TEXMF",
    "APPTAINER",
    "SINGULARITY",
)


class InputPathRefused(ValueError):
    """A compile source names, or holds a link to, a path outside its root."""

    def __init__(self, refused: list[str]):
        self.refused = list(refused)
        shown = "; ".join(self.refused[:5])
        more = "" if len(self.refused) <= 5 else f" (+{len(self.refused) - 5} more)"
        super().__init__(
            "The compile was refused: it would read outside the project. "
            f"{shown}{more}. Keep inputs, figures and bibliographies inside "
            "the project and name them by a path relative to it."
        )


def tex_env(build_dir: PathLike, base: Optional[Mapping[str, str]] = None) -> dict:
    """The environment of a TeX process whose private directory is ``build_dir``.

    Nothing is inherited except ``PATH``. ``HOME``, ``TMPDIR`` and
    ``TEXMFOUTPUT`` point into ``build_dir``; file access is paranoid and shell
    escape is off.
    """
    source = os.environ if base is None else base
    build = Path(build_dir)
    env = {
        "PATH": source.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(build),
        "TEXMFOUTPUT": str(build),
        "TEXMFVAR": str(build / ".texmf-var"),
        "TMPDIR": str(build),
        "LANG": "C.UTF-8",
        "max_print_line": "10000",
    }
    env.update(TEX_CONFINEMENT)
    return env


def engine_base_env(base: Optional[Mapping[str, str]] = None) -> dict:
    """The part of the caller's environment the script engine may inherit.

    An allow-list (see ``_ENGINE_ENV_NAMES`` / ``_ENGINE_ENV_PREFIXES``) plus
    the names in ``SCITEX_WRITER_ENGINE_ENV_PASSTHROUGH``, with the TeX
    confinement settings added so every TeX process the engine starts inherits
    them.
    """
    source = os.environ if base is None else base
    extra = {
        name.strip()
        for name in source.get(ENGINE_ENV_PASSTHROUGH_ENV, "").split(",")
        if name.strip()
    }
    env = {
        name: value
        for name, value in source.items()
        if name in _ENGINE_ENV_NAMES
        or name in extra
        or name.startswith(_ENGINE_ENV_PREFIXES)
    }
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    env.update(TEX_CONFINEMENT)
    # The engine's own processes no longer see what the decision was made
    # from, so it is passed on as decided.
    env[CONFINE_LINKS_ENV] = "refuse" if links_refused(source) else "allow"
    env[LIBRARY_LINK_ENV] = "own" if library_link_taken(source) else "refuse"
    env[CLAIM_SOURCES_ENV] = "project" if sources_confined(source) else "any"
    return env


def links_refused(base: Optional[Mapping[str, str]] = None) -> bool:
    """Whether a link that leads outside the root refuses the compile.

    ``SCITEX_WRITER_CONFINE_LINKS`` decides: ``refuse`` or ``allow``. Unset, a
    process that serves other people's projects (``DJANGO_SETTINGS_MODULE`` is
    set) refuses; a person compiling their own project on their own machine,
    where a link into e.g. a shared reference library is ordinary, is allowed.
    """
    source = os.environ if base is None else base
    declared = source.get(CONFINE_LINKS_ENV, "").strip().lower()
    if declared in ("refuse", "allow"):
        return declared == "refuse"
    return bool(source.get("DJANGO_SETTINGS_MODULE"))


def library_link_taken(base: Optional[Mapping[str, str]] = None) -> bool:
    """Whether the link to the user's own Scholar library is taken as ours.

    True in the standalone editor only, which makes that link itself
    (``_ports/workspace.py``) and serves the person at this machine. A process
    that serves the web decides by its settings alone, so no variable switches
    it on for a host, and a declared ``SCITEX_WRITER_CONFINE_LINKS=refuse``
    holds in the editor too. The engine, which has no settings, is told by
    :func:`engine_base_env`.
    """
    source = os.environ if base is None else base
    if not source.get("DJANGO_SETTINGS_MODULE"):
        return source.get(LIBRARY_LINK_ENV, "") == "own"
    if source.get(CONFINE_LINKS_ENV, "").strip().lower() == "refuse":
        return False
    try:
        from django.conf import settings
    except ImportError:
        return False
    return settings.configured and (
        getattr(settings, "SCITEX_APP_MODE", "hub") == "standalone"
    )


def _is_own_library_link(path: Path, workspace: Path) -> bool:
    """Exactly the link the editor makes: its place, and its target as written."""
    return path == workspace / _LIBRARY_LINK and os.readlink(path) == str(
        Path.home() / _LIBRARY
    )


def sources_confined(base: Optional[Mapping[str, str]] = None) -> bool:
    """Whether a claim's source file must be a file of the project.

    ``SCITEX_WRITER_CLAIM_SOURCES`` decides: ``project`` or ``any`` (the script
    engine is told what the process that starts it does). Unset, a host that
    serves its users' projects says ``project``; a person's own machine, the
    standalone editor included, reads results from anywhere on it.
    """
    source = os.environ if base is None else base
    declared = source.get(CLAIM_SOURCES_ENV, "").strip().lower()
    if declared in ("project", "any"):
        return declared == "project"
    if not source.get("DJANGO_SETTINGS_MODULE"):
        return False
    try:
        from django.conf import settings
    except ImportError:
        return True
    if not settings.configured:
        return True
    return getattr(settings, "SCITEX_APP_MODE", "hub") != "standalone"


def confinement_root(
    workspace: PathLike, base: Optional[Mapping[str, str]] = None
) -> Path:
    """The directory a compile of ``workspace`` may read from.

    In order: ``SCITEX_WRITER_CONFINE_ROOT`` when set; the project root when
    ``workspace`` is ``<project>/.scitex/writer``, else ``workspace`` itself.

    On a personal machine (:func:`links_refused` is false) the root widens to
    the nearest ancestor holding a ``.git`` DIRECTORY, because media and shared
    inputs often live elsewhere in the enclosing repository. A process that
    serves other people's projects never widens: its own checkout may enclose
    every project it serves. Repository configuration is never consulted, so a
    ``.git`` file or a ``core.worktree`` setting cannot widen the root either.
    """
    source = os.environ if base is None else base
    declared = source.get(CONFINE_ROOT_ENV, "").strip()
    if declared:
        return Path(declared).resolve()
    ws = Path(workspace).resolve()
    root = ws
    if ws.parts[-2:] == (".scitex", "writer"):
        root = ws.parents[1]
    if links_refused(source):
        return root
    for candidate in (root, *root.parents):
        if (candidate / ".git").is_dir() and not (candidate / ".git").is_symlink():
            return candidate
    return root


# \input{..} \include{..} \includegraphics[..]{..} \verbatiminput{..}
# \lstinputlisting[..]{..} \bibliography{a,b} \addbibresource{..}
# \subfile{..} \includepdf[..]{..} \InputIfFileExists{..} \import{dir}{file}
_BRACED = re.compile(
    r"\\(?P<cmd>input|include|includeonly|includegraphics|includepdf|includesvg"
    r"|verbatiminput|VerbatimInput|lstinputlisting|bibliography|addbibresource"
    r"|subfile|subfileinclude|InputIfFileExists|IfFileExists|import|subimport"
    r"|inputminted|pgfplotstableread|csvreader|DTLloaddb)\*?"
    r"\s*(?:\[[^\]]*\]\s*)*\{(?P<arg>[^{}]*)\}"
)
# TeX primitives: \input name   and   \openin<n>=name
_PRIMITIVE = re.compile(r"\\input\s+(?P<arg>[^\s{}\\%]+)")
_OPENIN = re.compile(r"\\openin\s*\\?[A-Za-z0-9@]*\s*=?\s*\{?(?P<arg>[^\s{}\\%]+)")
_COMMENT = re.compile(r"(?<!\\)%.*")
_LISTED = {"bibliography", "includeonly"}
_SOURCE_SUFFIXES = {".tex", ".sty", ".cls", ".ltx", ".tikz", ".bbx", ".cbx", ".def"}
_SKIP_DIRS = {".git", "node_modules", "__pycache__"}
# What a name may be completed with before it is opened.
_COMPLETIONS = ("", ".tex", ".bib", ".sty", ".cls", ".pdf", ".png", ".jpg", ".eps")


def _named_paths(text: str) -> Iterable[str]:
    body = _COMMENT.sub("", text)
    for match in _BRACED.finditer(body):
        arg = match.group("arg")
        parts = arg.split(",") if match.group("cmd") in _LISTED else [arg]
        for part in parts:
            yield part.strip()
    for pattern in (_PRIMITIVE, _OPENIN):
        for match in pattern.finditer(body):
            yield match.group("arg").strip()


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


# TeX distribution trees a source may legitimately name by absolute path.
_TEX_TREES = (
    "/usr/share/texlive",
    "/usr/share/texmf",
    "/usr/share/texmf-dist",
    "/usr/local/texlive",
    "/usr/local/share/texmf",
    "/var/lib/texmf",
    "/etc/texmf",
    "/opt/texlive",
    "/Library/TeX",
)


def allowed_roots(
    root: PathLike, base: Optional[Mapping[str, str]] = None
) -> tuple:
    """Every directory a compile may read from, ``root`` first.

    Besides the project (``root``): the installed package, which holds the
    read-only engine and template (and ``SCITEX_WRITER_ENGINE_ROOT`` when it
    names another engine), and the TeX distribution trees. None of these is
    writable by the author of a project, so none widens what a project reaches.
    """
    source = os.environ if base is None else base
    roots = [Path(os.path.realpath(root))]
    package = Path(os.path.realpath(__file__)).parent.parent
    roots.append(package)
    engine = source.get("SCITEX_WRITER_ENGINE_ROOT", "").strip()
    if engine:
        roots.append(Path(os.path.realpath(engine)))
    roots.extend(Path(tree) for tree in _TEX_TREES)
    return tuple(roots)


def outside_target(
    path: PathLike, root: PathLike, follow: bool = True
) -> Optional[Path]:
    """The existing object outside the allowed roots that ``path`` would reach.

    ``None`` when ``path`` stays inside ``root`` (or the package and TeX trees,
    see :func:`allowed_roots`) or names nothing that exists. A relative
    ``path`` is taken from the working directory, as an ``open`` would.
    ``follow`` resolves symbolic links in the final path (what an ``open``
    does); without it only the written path is judged. Either way the parent
    directories are compared in resolved form, so a project that is itself
    reached through a link is still its own root.
    """
    roots = allowed_roots(root)
    written = Path(os.path.abspath(path))
    if follow:
        target = Path(os.path.realpath(written))
    else:
        target = Path(os.path.realpath(written.parent)) / written.name
    if any(_inside(target, top) for top in roots):
        return None
    if not follow and any(_inside(written, top) for top in roots):
        return None
    return target if os.path.lexists(target) else None


def _check_name(name: str, bases: list[Path], root: Path, follow: bool) -> Optional[str]:
    """Why ``name`` is refused, or None. Unresolvable names are left to TeX."""
    if not name or any(ch in name for ch in "\\#$^~") or "\x00" in name:
        return None  # a macro or parameter: the TeX-level settings decide
    path = Path(name)
    if path.is_absolute():
        candidates = [path]
    elif name.startswith("./"):
        candidates = [bases[-1] / path]  # the working directory, by convention
    elif ".." in path.parts:
        # TeX refuses any ``..``; only the readers that resolve against the
        # naming file's directory can follow one.
        candidates = [bases[0] / path]
    else:
        candidates = [base / path for base in bases]
    for candidate in candidates:
        for completion in _COMPLETIONS:
            if outside_target(str(candidate) + completion, root, follow=follow):
                return (
                    "absolute path outside the project"
                    if path.is_absolute()
                    else "path leads outside the project"
                )
    return None


def escaping_paths(
    workspace: PathLike,
    *,
    root: Optional[PathLike] = None,
    texts: Optional[Mapping[str, str]] = None,
    scan_tree: bool = True,
    refuse_links: Optional[bool] = None,
) -> list[str]:
    """What in a compile would read outside ``root`` (empty when nothing would).

    A name or a link is refused when it designates something that EXISTS
    outside ``root``; a path that leaves the root and finds nothing reads
    nothing and is left alone. Checked over ``workspace``:

    * every path named by an input command (``\\input``, ``\\include``,
      ``\\includegraphics``, ``\\verbatiminput``, ``\\lstinputlisting``,
      ``\\bibliography``, ``\\openin`` and their relatives) in a TeX source,
      resolved the way its readers resolve it: against the directory of the
      naming file, and against the working directory;
    * with ``refuse_links`` (default: :func:`links_refused`), every symbolic
      link in the tree (except the standalone editor's own, see
      :func:`library_link_taken`), and every named path after resolving links.

    ``texts`` adds sources that are not on disk yet (name -> content), resolved
    against ``workspace``. ``scan_tree=False`` checks ``texts`` only.
    """
    ws = Path(os.path.realpath(workspace))
    top = Path(os.path.realpath(root)) if root is not None else confinement_root(ws)
    follow = links_refused() if refuse_links is None else refuse_links
    own_library = follow and library_link_taken()
    refused: list[str] = []

    def scan(label: str, text: str, bases: list[Path]) -> None:
        for name in _named_paths(text):
            reason = _check_name(name, bases, top, follow)
            if reason:
                refused.append(f"{label}: {name!r} ({reason})")

    for label, text in (texts or {}).items():
        scan(label, text, [ws])

    if not scan_tree or not ws.is_dir():
        return refused

    for current, dirs, files in os.walk(ws, followlinks=False):
        here = Path(current)
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        if follow:
            for entry in [*dirs, *files]:
                path = here / entry
                if not path.is_symlink():
                    continue
                if own_library and _is_own_library_link(path, ws):
                    continue
                if outside_target(path, top):
                    refused.append(
                        f"{path.relative_to(ws)}: link leads outside the project"
                    )
        # never descend through a link, whatever it points at
        dirs[:] = [d for d in dirs if not (here / d).is_symlink()]
        for entry in files:
            path = here / entry
            if path.suffix.lower() not in _SOURCE_SUFFIXES or path.is_symlink():
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            scan(str(path.relative_to(ws)), text, [here, ws])
    return refused


def refuse_escaping_paths(
    workspace: PathLike,
    *,
    root: Optional[PathLike] = None,
    texts: Optional[Mapping[str, str]] = None,
    scan_tree: bool = True,
    refuse_links: Optional[bool] = None,
) -> None:
    """Raise :class:`InputPathRefused` when :func:`escaping_paths` finds any."""
    refused = escaping_paths(
        workspace,
        root=root,
        texts=texts,
        scan_tree=scan_tree,
        refuse_links=refuse_links,
    )
    if refused:
        raise InputPathRefused(refused)


def main(argv: Optional[list] = None) -> int:
    """``python -m scitex_writer._compile._confine <workspace>``: 0, or 77 + reason.

    Writes to the caller's stderr directly: this module is also loaded as a
    plain file by the compile worker and imports the standard library only.
    """
    import sys

    args = sys.argv[1:] if argv is None else list(argv)
    if len(args) != 1:
        sys.stderr.write("usage: python -m scitex_writer._compile._confine <workspace>\n")
        return 2
    try:
        refuse_escaping_paths(args[0])
    except InputPathRefused as refusal:
        lines = [f"ERRO: {refusal}", *(f"ERRO:   {item}" for item in refusal.refused)]
        sys.stderr.write("\n".join(lines) + "\n")
        return 77
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# EOF
