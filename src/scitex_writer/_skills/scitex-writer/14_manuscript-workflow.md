---
description: |
  [TOPIC] Manuscript Workflow
  [DETAILS] Complete manuscript workflow from project creation to submission..
tags: [scitex-writer-manuscript-workflow]
---

# Manuscript Workflow

## 1. Create Project
```bash
scitex-writer create-project my-paper
cd my-paper/.scitex/writer          # run the steps below here
```

## 2. Write Sections
Edit the LaTeX files in `01_manuscript/contents/`: abstract, introduction, methods, results, discussion.

## 3. Add Figures
```bash
scitex-writer figures add 01_results fig.png "Results" --label fig:results
```

## 4. Add Tables
```bash
scitex-writer tables add 01_summary data.csv "Summary" --label tab:summary
```

## 5. Manage Bibliography
```bash
scitex-writer bib add "$(cat citation.bib)"     # one BibTeX entry, as text
scitex-writer bib merge
```
scitex-scholar adds missing metadata: see [11_bibliography.md](11_bibliography.md).

## 6. Track Claims
Link claims to computational evidence: see [13_claims.md](13_claims.md).

## 7. Check Guidelines
```bash
scitex-writer guidelines list
scitex-writer guidelines show-abstract
```

## 8. Compile
```bash
scitex-writer compile-manuscript
scitex-writer compile-supplementary
scitex-writer compile-revision
```

## 9. Export
```bash
scitex-writer migration export . --output overleaf.zip    # Overleaf
scitex-writer export-manuscript --output-dir submission   # arXiv tarball
```

## Directory Structure
```
my-paper/.scitex/writer/
├── 00_shared/          # title, authors, keywords, bib_files/*.bib
├── 01_manuscript/      # contents/*.tex, contents/figures/, contents/tables/
├── 02_supplementary/
├── 03_revision/
└── config.yaml
```
