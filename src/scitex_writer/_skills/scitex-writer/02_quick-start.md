---
description: |
  [TOPIC] scitex-writer Quick Start
  [DETAILS] Smallest useful example — create a project and compile a manuscript via the CLI.
tags: [scitex-writer-quick-start]
---

# Quick Start

## Create a project and compile

```bash
scitex-writer create-project my-paper
cd my-paper/.scitex/writer          # the workspace of the project
scitex-writer compile-manuscript
```

The PDF is `01_manuscript/manuscript.pdf`. Edit the sections in
`01_manuscript/contents/*.tex` and the title and authors in `00_shared/`, then
run the same command again.
Without TeX on the machine, `scitex-writer containers install texlive -y`
installs it in a container (`scitex-writer list-engines` shows what is found).

## Add a figure / table / bib entry

Run these in the workspace, or pass it with `-p my-paper/.scitex/writer`. From
the project root they write to a `01_manuscript/` that the compile does not read.

```bash
scitex-writer figures add main results.png "Main result"    # label fig:main
scitex-writer tables  add stats stats.csv "Test statistics" # label tab:stats
scitex-writer bib     add citation.bib
```

## Python API

```python
import scitex_writer as sw

w = sw.Writer(project_dir="./my-paper/.scitex/writer")  # the workspace, not the project root
result = w.compile_manuscript()
print(result.output_pdf)
```

## Next steps

- `06_quick-start.md` — extended walkthrough
- `04_cli-reference.md` — full CLI surface
- `10_compilation.md` — manuscript / supp / revision modes
- `13_claims.md` — verifiable `\vclaim{}` linked to scitex-clew sessions
