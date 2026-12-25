---
description: |
  [TOPIC] scitex-writer Python API
  [DETAILS] Top-level public surface — Writer facade, ensure_workspace, gui launcher, usage helper, dataclass result types, and submodule namespaces (bib, claim, compile, figures, tables, project, migration, guidelines, prompts, export).
tags: [scitex-writer-python-api]
---

# Python API

Top-level public surface re-exported from `scitex_writer`.

## Core

| Name                | Purpose                                                  |
|---------------------|----------------------------------------------------------|
| `Writer`            | Project facade — compile, manage figures/tables/bib      |
| `ensure_workspace`  | Set up a project workspace (idempotent)                  |
| `gui`               | Launch the browser-based editor (Django-backed)          |
| `usage`             | Long-form usage guide as a string                        |

## Result dataclasses (re-exported under `_*` aliases)

| Name                      | Returned by                                |
|---------------------------|--------------------------------------------|
| `_CompilationResult`      | `Writer.compile_manuscript()` etc.         |
| `_ManuscriptTree`         | Manuscript directory introspection         |
| `_RevisionTree`           | Revision letter introspection              |
| `_SupplementaryTree`      | Supplementary materials introspection      |

## Submodule namespaces

| Module       | Purpose                                                |
|--------------|--------------------------------------------------------|
| `bib`        | List / add / remove / merge BibTeX entries             |
| `claim`      | `\vclaim{}` traceable assertions                       |
| `claims`     | All claims of a workspace: load, add, render           |
| `compile`    | Compile manuscript / supplementary / revision          |
| `figures`    | List / add / remove / convert figure assets            |
| `tables`     | List / add / remove / `csv_to_latex`                   |
| `project`    | New project (no network needed), info, get_pdf         |
| `migration`  | Import / export Overleaf ZIPs                          |
| `guidelines` | IMRAD writing tips                                     |
| `prompts`    | AI2 Asta prompts for manuscript workflows              |
| `export`     | Export for arXiv submission                            |
| `checks`     | Pre-submission checks (references, limits, overflow …) |
| `article`    | Render article bundles in a layout profile             |
| `update`     | Sync template files from the installed package         |
| `count_words` | Words (Japanese: characters), figures, tables         |
| `citation_style` | Set the active `\bibliographystyle`               |
| `cleanup`    | Sweep LaTeX build artefacts                            |

## Example

```python
import scitex_writer as sw

w = sw.Writer(project_dir="./my-paper/.scitex/writer")  # the workspace, not the project root
result = w.compile_manuscript()
assert result.success
print(result.output_pdf, result.log_file)
```

See `04_cli-reference.md` for the CLI and `05_mcp-tools.md` for the MCP tools.
