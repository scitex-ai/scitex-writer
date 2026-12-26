#!/usr/bin/env python3
"""The version of the PAPER, on every page.

A printed or scanned sheet should say which draft it belongs to. So every
compile draws one line at the foot of each page, on the left, a little below the
page number: ``Draft v0.7, 2026-12-26 16:38``. The version is the git tag of
the paper; without a tag the line holds the date and the time alone. It is on by
default and is turned off for the submission.

(The version of scitex-writer itself is another line: see ``_version_truth``.)
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Mapping, Optional

from ..._utils._git_run import run_git

#: ``0/false/no/off``: no line. Other text: the version to print instead of the tag.
PAPER_VERSION_ENV = "SCITEX_WRITER_PAPER_VERSION"
#: The same in the workspace ``config.yaml``: ``false``, or a version.
PAPER_VERSION_CONFIG_KEY = "paper_version"
#: Tags that name a version of the paper; the first kind that the history holds
#: counts. ``v1.0`` comes last: in a repository of software it may be the software's.
TAG_KINDS = ("paper-v[0-9]*", "manuscript-v[0-9]*", "v[0-9]*")

_OFF = {"0", "false", "no", "off"}
_ON = {"1", "true", "yes", "on"}
_UNSAFE = re.compile(r"[^0-9A-Za-z.+\-]")
_DESCRIBED = re.compile(r"(?:paper-|manuscript-)?(v.+)-(\d+)-g[0-9a-f]+")

# A line and a half below the page number: some title pages print the authors'
# addresses as low as the number. Never nearer than 14pt to the paper's edge.
# Drawn over the finished page, so it moves no line and adds no page, whatever
# the class puts into its foot. Date and time are TeX's own, so this file stays
# the same from compile to compile and SOURCE_DATE_EPOCH is respected as TeX does.
_LINE_TEX = r"""%% SciTeX paper version: foot of every page
\RequirePackage{atbegshi}
\newcount\ScitexHour \newcount\ScitexMinute
\ScitexHour=\time \divide\ScitexHour by 60
\ScitexMinute=\ScitexHour \multiply\ScitexMinute by -60 \advance\ScitexMinute by \time
\def\ScitexTwoDigits#1{\ifnum#1<10 0\fi\number#1}
\edef\ScitexPaperVersion{Draft@@VERSION@@, \number\year-\ScitexTwoDigits\month-\ScitexTwoDigits\day\space\ScitexTwoDigits\ScitexHour:\ScitexTwoDigits\ScitexMinute}
\edef\ScitexThisPart{\jobname}
\edef\ScitexSupplement{\detokenize{supplementary}}
\ifx\ScitexThisPart\ScitexSupplement
  \edef\ScitexPaperVersion{\ScitexPaperVersion\space(supplement)}
\fi
\newdimen\ScitexFootLeft \newdimen\ScitexFootDown
\AtBeginShipout{%
  \ScitexFootLeft=\oddsidemargin
  \csname if@twoside\endcsname\ifodd\value{page}\else\ScitexFootLeft=\evensidemargin\fi\fi
  \ScitexFootDown=\dimexpr1in+\voffset+\topmargin+\headheight+\headsep+\textheight+\footskip+18pt\relax
  \ifdim\ScitexFootDown>\dimexpr\paperheight-14pt\relax\ScitexFootDown=\dimexpr\paperheight-14pt\relax\fi
  \AtBeginShipoutUpperLeft{%
    \setlength{\unitlength}{1pt}%
    \put(\csname strip@pt\endcsname\dimexpr1in+\hoffset+\ScitexFootLeft\relax,%
         \csname strip@pt\endcsname\dimexpr-\ScitexFootDown\relax){%
      \hbox to 0pt{\normalfont\footnotesize\csname normalcolor\endcsname\ScitexPaperVersion\hss}}}}
"""


def _clean(text: str) -> str:
    """A version that is safe in TeX, with its ``v``."""
    kept = _UNSAFE.sub("", text.strip())
    return f"v{kept}" if kept[:1].isdigit() else kept


def tagged_version(workspace: Path) -> str:
    """The version of the paper from its git tag; '' without one.

    ``v0.7`` at the tag itself, ``v0.7+3`` three commits after it: the text may
    have changed since. Changes that are not committed do not show, because the
    compile itself changes files that are tracked.
    """
    for kind in TAG_KINDS:
        try:
            done = run_git(
                ["describe", "--tags", "--long", "--match", kind],
                workspace,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return ""
        found = _DESCRIBED.fullmatch(done.stdout.strip())
        if done.returncode == 0 and found:
            later = int(found.group(2))
            return _clean(found.group(1)) + (f"+{later}" if later else "")
    return ""


def _configured(workspace: Path):
    import yaml

    try:
        data = yaml.safe_load((workspace / "config.yaml").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return None
    return data.get(PAPER_VERSION_CONFIG_KEY) if isinstance(data, dict) else None


def resolve_paper_version(
    workspace: Path, environ: Optional[Mapping[str, str]] = None
) -> Optional[str]:
    """The version to print, '' for date and time alone, None for no line.

    ``$SCITEX_WRITER_PAPER_VERSION``, then ``paper_version:`` in the workspace
    ``config.yaml``, then the git tag.
    """
    env = os.environ if environ is None else environ
    said = (env.get(PAPER_VERSION_ENV) or "").strip()
    if not said:
        value = _configured(Path(workspace))
        said = "" if value is None else str(value).strip()
    if said.lower() in _OFF:
        return None
    if said and said.lower() not in _ON:
        return _clean(said)
    return tagged_version(Path(workspace))


def paper_version_tex(version: Optional[str]) -> str:
    """The TeX that draws the line; nothing for None."""
    if version is None:
        return ""
    shown = _clean(version)
    return _LINE_TEX.replace("@@VERSION@@", f" {shown}" if shown else "")


# EOF
