---
description: |
  [TOPIC] Quick Start
  [DETAILS] Basic manuscript workflow — create project, add content, compile PDF..
tags: [scitex-writer-quick-start]
---

# Quick Start

```python
import scitex_writer as sw

# Create the workspace ./my-paper/.scitex/writer if it is missing, then open it
sw.ensure_workspace("./my-paper", git_strategy="child")
writer = sw.Writer("./my-paper/.scitex/writer")

# Compile manuscript to PDF
result = writer.compile_manuscript()
# result.output_pdf → Path to generated PDF

# Compile supplementary
result = writer.compile_supplementary()

# Compile revision with tracked changes
result = writer.compile_revision()

# Get compiled PDF
pdf = writer.get_pdf("manuscript")
```

## Pre-compilation checks (#44, #45)

```python
import scitex_writer as sw

ws = "./my-paper/.scitex/writer"

# Validate every \ref / \cite / \label resolves (otherwise PDF shows ??)
result = sw.checks.references(ws)
if result["summary"]["errors"]:
    raise SystemExit(result["stdout"])

# Validate figure/table reference order, preview the renumber, then apply
sw.checks.float_order(ws, dry_run=True)
sw.checks.float_order(ws, fix=True)
```

Both return ``{success, exit_code, summary, stdout, stderr}``. Same
logic is exposed over MCP as ``writer_checks_references`` and
``writer_checks_float_order``, and wired into ``check_project.sh``.

## Key Classes

- `Writer` — Main class for manuscript operations
- `CompilationResult` — Result of compilation (`success`, `output_pdf`, `log_file`, `errors`)
- `ManuscriptTree` — Manuscript directory structure
- `RevisionTree` — Revision directory structure
- `SupplementaryTree` — Supplementary materials structure
