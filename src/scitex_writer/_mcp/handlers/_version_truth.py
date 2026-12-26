#!/usr/bin/env python3
"""Establish the engine's own version truthfully, or refuse to state one.

A package's version lives in metadata *adjacent* to its code, not in the code.
When an environment holds more than one scitex-writer distribution,
``importlib.metadata.version()`` resolves one of them by scan order and returns
it with no indication that the question was ambiguous -- a confident answer to
an unanswerable question.

That matters here more than it would elsewhere: the compile stamps this version
into the manuscript's PDF provenance metadata. A guessed version becomes a
durable falsehood in a published scientific artifact -- one that survives in the
file long after the environment is repaired, and which no later reader can
detect from the PDF alone.

So when the version cannot be established, we refuse to stamp rather than stamp
a guess. The decision logic is pure: callers pass in the facts, so it can be
tested against real inputs instead of a patched interpreter.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Mapping, Optional

from ..._utils._workspace_files import UNREADABLE, WorkspaceFiles

REMEDY = (
    "Remove the stale distribution so the version is unambiguous:\n"
    "    pip uninstall -y scitex-writer && pip install 'scitex-writer[all]'"
)


def describe_ambiguous_metadata(versions: list[str]) -> str:
    """Explain why no version can be stated, naming every candidate."""
    shown = ", ".join(sorted(versions))
    return (
        f"scitex-writer cannot determine its own version: {len(versions)} "
        f"installed distributions claim the name scitex-writer ({shown}). "
        f"importlib.metadata resolves one of them by directory scan order, so "
        f"any version reported now is a coin-flip.\n\n"
        f"Refusing to stamp a guessed engine version into the PDF's provenance "
        f"metadata: the manuscript would assert it was built by a version that "
        f"did not build it, and would keep asserting it after this environment "
        f"is fixed.\n\n" + REMEDY
    )


def resolve_stamp_version(installed: list[str], declared: str) -> str:
    """Return the version safe to stamp, or raise naming the ambiguity.

    ``installed`` are the versions of every installed distribution claiming the
    scitex-writer name; ``declared`` is what the package reports as its own
    version. This function's job is to *veto* ``declared`` when the metadata it
    came from was ambiguous -- not to re-derive it. An empty ``installed`` is
    not ambiguous: running from a source tree with nothing installed is a
    legitimate state, and ``declared`` falls back to pyproject.toml there.
    """
    distinct = sorted(set(installed))
    if len(distinct) > 1:
        raise RuntimeError(describe_ambiguous_metadata(distinct))
    return declared


#: Env var / config key that turns the last-page footer off (default ON).
#: The same spelling the vendored ``scripts/python/_signature_footer.py`` reads,
#: so one knob controls every "Compiled with SciTeX Writer" line.
SIGNATURE_FOOTER_ENV = "SCITEX_WRITER_SIGNATURE_FOOTER"
SIGNATURE_FOOTER_CONFIG_KEY = "signature_footer"

#: Marks the footer block inside the stamp. The flattener inlines the stamp into
#: ``<doc>.tex``; ``compile_tex_structure`` skips its older per-page footer when
#: it sees this, so a PDF never carries two "Compiled with" lines.
STAMP_FOOTER_SENTINEL = "%% SciTeX compile stamp: last-page footer"

_SAFE_VERSION = re.compile(r"[^0-9A-Za-z.+\-]")

# The footer is a zero-size picture overlaid at shipout, so it cannot move a
# line or add a page. "Last page" is the shipout count the previous pass wrote
# to the .aux: undefined on a first pass (nothing is drawn), exact from the
# second pass on, which every non-draft engine run reaches. No @-letter macro
# names: an older packages.tex inputs this file inside an \IfFileExists
# argument, where a \makeatletter here would take effect too late.
_FOOTER_TEX = r"""%(sentinel)s
\RequirePackage{atbegshi}
\newcount\ScitexStampShipped
\AtBeginShipout{%%
  \global\advance\ScitexStampShipped 1
  \immediate\write\csname @mainaux\endcsname{\gdef\string\ScitexStampLast{\the\ScitexStampShipped}}%%
  \ifdefined\ScitexStampLast
    \ifnum\ScitexStampShipped=\ScitexStampLast\relax
      \AtBeginShipoutUpperLeft{\ScitexStampFooter}%%
    \fi
  \fi}
\def\ScitexStampFooter{%%
  \setlength{\unitlength}{1pt}%%
  \put(\csname strip@pt\endcsname\dimexpr\paperwidth-8mm\relax,%%
       \csname strip@pt\endcsname\dimexpr-\paperheight+4mm\relax){%%
    \makebox(0,0)[rb]{\normalfont\fontsize{6}{7}\selectfont\sffamily
      \ScitexStampIcon\ifdefined\color\color{gray}\fi\ScitexCompiledWith}}}
\def\ScitexStampIcon{%%
  \ifdefined\ScitexWriterIcon\ifdefined\includegraphics
    \expandafter\IfFileExists\expandafter{\ScitexWriterIcon}{%%
      \raisebox{-0.2em}{\includegraphics[height=1em]{\ScitexWriterIcon}}\kern0.3em}{}%%
  \fi\fi}
"""


def _clean_version(version: Optional[str]) -> str:
    """A version safe inside TeX and PDF strings ('' when there is none)."""
    if version is None:
        return ""
    text = _SAFE_VERSION.sub("", str(version).strip())
    return "" if text.lower() == "unknown" else text


def compiled_with_text(version: str, scitex_version: Optional[str] = None) -> str:
    """The one-line footer text, as plain text (what a reader of the PDF sees)."""
    line = f"Compiled with SciTeX Writer v{_clean_version(version)}"
    umbrella = _clean_version(scitex_version)
    return f"{line} · scitex v{umbrella}" if umbrella else line


def version_stamp_tex(
    version: str,
    scitex_version: Optional[str] = None,
    footer: bool = True,
    icon: Optional[str] = None,
) -> str:
    """Render the LaTeX provenance stamp for a version known to be truthful.

    Always sets the PDF ``/Creator`` and ``/Producer`` (hyperref finalises the
    Info dictionary at ``\\begin{document}``, and the stamp is input from the
    preamble). With ``footer`` it also draws ``compiled_with_text`` on the last
    page only.
    """
    writer = _clean_version(version)
    umbrella = _clean_version(scitex_version)
    creator = f"SciTeX Writer v{writer}" + (
        f" (scitex v{umbrella})" if umbrella else ""
    )
    shown = f"Compiled with SciTeX Writer v{writer}" + (
        f" \\textperiodcentered{{}} scitex v{umbrella}" if umbrella else ""
    )
    tex = (
        "%% GENERATED by the installed scitex-writer on every compile; edits are overwritten.\n"
        f"\\def\\ScitexWriterVersion{{{writer}}}\n"
        f"\\def\\ScitexVersion{{{umbrella}}}\n"
        f"\\def\\ScitexCompiledWith{{{shown}}}\n"
        f"\\hypersetup{{pdfcreator={{{creator}}},pdfproducer={{SciTeX Writer v{writer}}}}}\n"
    )
    if footer:
        if icon and _SAFE_ICON.fullmatch(icon):
            # Writer's mark before the footer text, when the file is there.
            tex += f"\\def\\ScitexWriterIcon{{{icon}}}\n"
        tex += _FOOTER_TEX % {"sentinel": STAMP_FOOTER_SENTINEL}
    return tex


#: Writer's official mark -- the SciTeX package icon set's Writer icon, Font
#: Awesome Free "file-pen" (CC BY 4.0, ``_assets/FONT_AWESOME_FREE_LICENSE.txt``)
#: -- as a vector PDF in SciTeX navy, converted once from ``icon.svg`` beside
#: it (the sidecar ``.source.json`` records the SVG's SHA-256). Nothing is
#: converted at compile time.
WRITER_ICON_PDF = Path(__file__).resolve().parents[2] / "_assets" / "writer.pdf"
WRITER_ICON_RELPATH = Path("00_shared") / "scitex-writer-icon.pdf"
_SAFE_ICON = re.compile(r"[A-Za-z0-9._/-]+\.pdf")


def place_writer_icon(workspace: Path) -> Optional[str]:
    """Copy Writer's mark into ``<workspace>/00_shared``; its compile-relative path.

    The compile runs from the workspace, so the returned path is what
    ``\\includegraphics`` resolves. None when the file cannot be placed (the
    footer is then drawn without it).
    """
    files = WorkspaceFiles(workspace)
    try:
        data = WRITER_ICON_PDF.read_bytes()
        try:
            placed = files.read_bytes(WRITER_ICON_RELPATH)
        except FileNotFoundError:
            placed = None
        if placed != data:
            files.write_bytes(WRITER_ICON_RELPATH, data)
    except UNREADABLE:
        return None
    return WRITER_ICON_RELPATH.as_posix()


def scitex_umbrella_version() -> Optional[str]:
    """The installed ``scitex`` umbrella package's version, or None."""
    import importlib.metadata as md

    try:
        return md.version("scitex")
    except md.PackageNotFoundError:
        return None


def _config_bool(path: Path, key: str) -> Optional[bool]:
    """``key`` from a YAML mapping file, when it is a boolean; else None."""
    if not path.is_file():
        return None
    import yaml

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None
    value = data.get(key) if isinstance(data, dict) else None
    return value if isinstance(value, bool) else None


def resolve_footer_enabled(
    workspace: Path,
    explicit: Optional[bool] = None,
    environ: Optional[Mapping[str, str]] = None,
    home: Optional[Path] = None,
) -> bool:
    """Whether the last-page footer is drawn. Default ON.

    Precedence: ``explicit`` argument, then ``$SCITEX_WRITER_SIGNATURE_FOOTER``
    (``0/false/no/off`` disable, anything else non-empty enables), then
    ``signature_footer:`` in the workspace ``config.yaml``, then in
    ``~/.scitex/writer/config.yaml``.
    """
    if explicit is not None:
        return explicit
    env = os.environ if environ is None else environ
    raw = (env.get(SIGNATURE_FOOTER_ENV) or "").strip().lower()
    if raw:
        return raw not in ("0", "false", "no", "off")
    for config in (
        Path(workspace) / "config.yaml",
        (Path.home() if home is None else Path(home))
        / ".scitex"
        / "writer"
        / "config.yaml",
    ):
        value = _config_bool(config, SIGNATURE_FOOTER_CONFIG_KEY)
        if value is not None:
            return value
    return True


def project_stamp_tex(
    workspace: Path, version: str, footer: Optional[bool] = None
) -> str:
    """The stamp a given workspace gets: umbrella version, its footer setting and the paper's version."""
    from ._paper_version import paper_version_tex, resolve_paper_version

    enabled = resolve_footer_enabled(workspace, explicit=footer)
    return version_stamp_tex(
        version,
        scitex_version=scitex_umbrella_version(),
        footer=enabled,
        icon=place_writer_icon(workspace) if enabled else None,
    ) + paper_version_tex(resolve_paper_version(workspace))


def installed_versions(name: str = "scitex-writer") -> list[str]:
    """Every version claimed by an installed distribution with this name."""
    import importlib.metadata as md

    want = name.lower().replace("_", "-")
    return [
        d.version
        for d in md.distributions()
        if (d.metadata["Name"] or "").lower().replace("_", "-") == want
    ]


def _source_tree_version(
    package_file: str, name: str = "scitex-writer"
) -> Optional[str]:
    """The version declared by the source tree the RUNNING CODE sits in.

    THE CASE THIS EXISTS FOR, measured 2026-09-17 on this container's dev
    checkout: ``importlib.metadata.version("scitex-writer")`` said **2.42.0**
    while the code being executed was 2.43.5's. An editable install's metadata
    is written once and never updated by later commits, so the compile stamped a
    PDF with a version that DID NOT COMPILE IT — the durable falsehood this
    module's docstring is about, arriving from the direction the ambiguity veto
    cannot see (one distribution, wrong version, so nothing looks ambiguous).

    A checkout's own ``pyproject.toml`` cannot lag its code: it IS the code's
    declaration. So when it sits where the running package expects it — two
    levels above the package directory, ``<repo>/src/scitex_writer/`` — and names
    this project, it wins.

    IN A WHEEL INSTALL NOTHING CHANGES: ``site-packages`` has no ``pyproject.toml``
    two levels up (and if some unrelated project's did sit there, the name check
    refuses it), so this returns ``None`` and metadata supplies the version.
    """
    from pathlib import Path

    candidate = Path(package_file).resolve().parents[2] / "pyproject.toml"
    if not candidate.is_file():
        return None
    try:
        for line in candidate.read_text(encoding="utf-8").splitlines():
            if line.startswith("name") and "=" in line:
                declared_name = line.split("=", 1)[1].strip().strip('"').strip("'")
                if declared_name.lower().replace("_", "-") != name.lower().replace(
                    "_", "-"
                ):
                    return None  # someone else's pyproject.toml, not ours
            if line.startswith("version") and "=" in line:
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        return None
    return None


def stamp_version(name: str = "scitex-writer") -> str:
    """THE version to stamp: one resolver for every writer of the stamp.

    Two writers put a version into a compiled manuscript's provenance metadata —
    the compile path (``_mcp/handlers/_compile.py``) and the re-vendor path
    (``_mcp/handlers/_update/_handler.py``) — and before this they resolved it two
    different ways (``importlib.metadata`` vs a hand-rolled pyproject read), which
    is how one PDF came to carry claims that disagreed with each other and with
    the code that produced it.

    Order, and why: the SOURCE TREE the running code lives in (it describes what
    is executing, and cannot lag it), then the installed distribution's version.
    Ambiguity — more than one distribution claiming the name — still raises
    rather than picking one by scan order, because a guessed version in a
    published artifact outlives the environment that guessed it.
    """
    import scitex_writer

    installed = installed_versions(name)
    distinct = sorted(set(installed))
    if len(distinct) > 1:
        raise RuntimeError(describe_ambiguous_metadata(distinct))
    return (
        _source_tree_version(scitex_writer.__file__, name) or scitex_writer.__version__
    )


#: The stamp every compile writes, relative to the writer workspace.
VERSION_STAMP_FILE = Path("00_shared") / "scitex_writer_version.tex"


def write_version_stamp(workspace: Path, version: Optional[str] = None) -> str:
    """Write the workspace's provenance stamp: THE one writer of that file.

    Every compile path calls this before LaTeX runs -- the Python API, CLI and
    MCP (``_compile._inject_version_stamp``) and the shell engine
    (``compile_*.sh`` via ``scripts/python/stamp_version.py``, which
    ``make compile`` runs). The shell path used not to, so a PDF built by
    2.51.18 still said "v2.51.15" until someone ran ``update-project``.

    ``version`` defaults to :func:`stamp_version` (what is running); the
    re-vendor path passes what it vendored. Fails loud: a stamp naming a
    version that did not build the PDF is worse than no PDF. Returns the
    version stamped.
    """
    workspace = Path(workspace)
    version = version or stamp_version()
    WorkspaceFiles(workspace).write_text(
        VERSION_STAMP_FILE, project_stamp_tex(workspace, version)
    )
    return version
