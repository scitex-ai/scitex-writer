#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/caption_title.py
# Purpose: Print a caption file's title as plain text for \pdfbookmark.
#
#          The shell float builders (process_tables_modules/03_csv2tex.src,
#          process_figures_modules/04_compilation.src) used a sed / bash regex
#          `\textbf{[^}]*}` that stopped at the first `}`, so a title holding a
#          command (\texttt{...}) produced an unbalanced \pdfbookmark argument
#          and LaTeX died with "Runaway argument". The logic lives in
#          scitex_writer._utils._caption_title (one definition for the Python
#          table renderer and the shell); this is its command-line face.
#
#          Prints NOTHING when the title cannot be read (or scitex-writer is not
#          importable): the caller then emits a bare "Table N" bookmark, which
#          is always valid LaTeX.
#
# Usage: python caption_title.py CAPTION.tex

import sys
from pathlib import Path


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: caption_title.py CAPTION.tex", file=sys.stderr)
        return 2
    try:
        from scitex_writer._utils._caption_title import caption_title

        lines = Path(args[0]).read_text(encoding="utf-8", errors="replace")
    except (ImportError, OSError) as exc:
        print(f"caption_title.py: {exc}", file=sys.stderr)
        return 0
    text = "\n".join(
        line for line in lines.splitlines() if not line.lstrip().startswith("%")
    )
    print(caption_title(text))
    return 0


if __name__ == "__main__":
    sys.exit(main())

# EOF
