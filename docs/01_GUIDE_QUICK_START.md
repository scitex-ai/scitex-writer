# Quick Start Guide

Follow the [installation guide](01_GUIDE_INSTALLATION.md#quick-start) to install
Writer and check that a LaTeX engine and a working `yq` are available.
The YAML check should print `ready`.

```bash
printf 'writer: ready\n' | yq -r '.writer'
```

## Create and compile a paper

```bash
scitex-writer create-project ./my-paper
scitex-writer compile-manuscript -p ./my-paper
scitex-writer gui open ./my-paper
```

The PDF is `my-paper/.scitex/writer/01_manuscript/manuscript.pdf`.
To preview the command without compiling, add `--dry-run` to
`compile-manuscript`. Use `--draft --no-diff` for a faster build while editing.

## Find your source files

Writer places the manuscript workspace under `my-paper/.scitex/writer/`. Paths
below are relative to that workspace.

| What to edit | Path |
| --- | --- |
| Title, authors, keywords | `00_shared/title.tex`, `00_shared/authors.tex`, `00_shared/keywords.tex` |
| Abstract, introduction, methods, results, discussion | `01_manuscript/contents/*.tex` |
| BibTeX references | `00_shared/bib_files/` |
| Supplementary materials | `02_supplementary/` |
| Revision response | `03_revision/` |

## Add a figure, table or citation

From the directory that contains `my-paper` and the input files:

```bash
scitex-writer figures add workflow workflow.png "Overview of the workflow" -p ./my-paper/.scitex/writer
scitex-writer tables add results results.csv "Summary of results" -p ./my-paper/.scitex/writer
scitex-writer bib add references.bib -p ./my-paper/.scitex/writer
```

Use `Figure~\ref{fig:workflow}` and `Table~\ref{tab:results}` in the
manuscript. Cite an entry using its BibTeX key, for example `\cite{Smith2023}`.
Recompile with `scitex-writer compile-manuscript -p ./my-paper`.

See the [content guide](01_GUIDE_CONTENT_CREATION.md) for figures and tables,
the [bibliography guide](01_GUIDE_BIBLIOGRAPHY.md) for references, and the
[agent guide](01_GUIDE_AGENTS.md) for agent workflows.
