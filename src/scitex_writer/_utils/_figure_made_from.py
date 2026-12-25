#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_figure_made_from.py

"""A picture the writer makes says, inside the file, what it was made from.

The date of a file does not tell whether a picture is up to date: a corrected
picture copied with ``cp -p`` or ``rsync -a`` is older than the JPEG made from
the wrong one. A picture made here therefore carries a mark with the hash of its
sources (a JPEG comment, a PNG text field). The mark also tells the writer's own
pictures from the author's: one without a mark is never replaced on a guess.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Callable, List, Optional, Sequence

_MARK = "Made by scitex-writer from sha256:"
_CROPPED = " cropped"
_FIELD = "Comment"

SAME = 12
"""Two pictures are the same up to this difference of a colour value (JPEG)."""


def mark_of(sources: Sequence[Path]) -> str:
    """The mark of a picture made from these files (their names and contents)."""
    digest = hashlib.sha256()
    for source in sources:
        if len(sources) > 1:
            digest.update(Path(source).name.encode("utf-8") + b"\0")
        digest.update(hashlib.sha256(Path(source).read_bytes()).digest())
    return _MARK + digest.hexdigest()


def read_mark(path: Path) -> Optional[str]:
    """The mark in a picture; None for one that the writer did not make."""
    from PIL import Image

    try:
        with Image.open(path) as image:
            found = image.info.get("comment") or image.info.get(_FIELD) or ""
    except (OSError, ValueError):
        return None
    if isinstance(found, bytes):
        found = found.decode("utf-8", errors="replace")
    return found if found.startswith(_MARK) else None


def is_cropped(mark: Optional[str]) -> bool:
    """True for the mark of a picture whose border was cut off."""
    return bool(mark) and mark.endswith(_CROPPED)


def cropped(mark: str) -> str:
    """The mark of the same picture without its border."""
    return mark if is_cropped(mark) else mark + _CROPPED


def save_marked(image, path: Path, mark: str, **options) -> None:
    """Save ``image`` with ``mark``; a reader sees the old file or the new one."""
    path = Path(path)
    beside = path.with_name(f".{path.name}.new")
    if path.suffix.lower() == ".png":
        from PIL.PngImagePlugin import PngInfo

        info = PngInfo()
        info.add_text(_FIELD, mark)
        image.save(beside, "PNG", pnginfo=info, **options)
    else:
        options.setdefault("quality", "keep" if image.format == "JPEG" else 95)
        image.save(beside, "JPEG", comment=mark.encode("utf-8"), **options)
    os.replace(beside, path)


def _look_the_same(one: Path, other: Path) -> bool:
    from PIL import Image, ImageChops

    with Image.open(one) as a, Image.open(other) as b:
        if a.size != b.size:
            return False
        extrema = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getextrema()
    return max(high for _, high in extrema) <= SAME


def make_from(
    sources: Sequence[Path],
    dst: Path,
    make: Callable[[Path], object],
    *,
    own_folder: bool,
    warnings: Optional[List[str]] = None,
) -> bool:
    """Make ``dst`` from ``sources`` unless it was made from exactly these.

    ``make`` writes the picture to the path it gets. A ``dst`` without a mark is
    the author's, or of a writer that set no marks. It is replaced where it is
    the same picture or, in the folder of the made pictures (``own_folder``),
    where it is older than its source. Else it stays and ``warnings`` says so.
    Returns True when a new picture was made.
    """
    from PIL import Image

    dst = Path(dst)
    mark = mark_of(sources)
    old = read_mark(dst) if dst.exists() else None
    if old == mark:
        return False
    fresh = dst.with_name(f".{dst.stem}.fresh{dst.suffix}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        make(fresh)
        same = False
        if dst.exists() and old is None:
            same = _look_the_same(fresh, dst)
            newest = max(Path(s).stat().st_mtime for s in sources)
            stale = own_folder and dst.stat().st_mtime < newest
            if same and not own_folder:
                return False
            if not same and not stale:
                if warnings is not None:
                    names = ", ".join(Path(s).name for s in sources)
                    warnings.append(
                        f"{dst.name} does not show the same as {names}. The PDF "
                        f"prints {dst.name}. To print {names}, delete {dst}."
                    )
                return False
        with Image.open(fresh) as image:
            dpi = image.info.get("dpi")
            save_marked(image, dst, mark, **({"dpi": dpi} if dpi else {}))
        return not same
    finally:
        fresh.unlink(missing_ok=True)


__all__ = [
    "cropped",
    "is_cropped",
    "make_from",
    "mark_of",
    "read_mark",
    "save_marked",
]

# EOF
