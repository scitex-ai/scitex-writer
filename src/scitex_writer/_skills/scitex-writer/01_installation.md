---
description: |
  [TOPIC] scitex-writer Installation
  [DETAILS] pip install scitex-writer with the optional [all] extra; LaTeX; smoke verify.
tags: [scitex-writer-installation]
---

# Installation

## Standard

```bash
pip install scitex-writer
```

## Optional extras

| Extra | Adds                                                               |
|-------|--------------------------------------------------------------------|
| `all` | desktop window, scitex-scholar citation checks, scitex-clew claims |

```bash
uv pip install 'scitex-writer[all]'
pip install 'scitex-writer[all]'
```

LaTeX itself (a TeX distribution such as TeX Live) must be available on
`PATH` for compilation — `scitex-writer` shells out to `latexmk` /
`pdflatex` / `bibtex`:

```bash
scitex-writer list-deps --apt               # prints the apt-get install line
scitex-writer containers install texlive    # or builds a container with LaTeX
```

## Verify

```bash
python -c "import scitex_writer; print(scitex_writer.__version__)"
scitex-writer --help
```
