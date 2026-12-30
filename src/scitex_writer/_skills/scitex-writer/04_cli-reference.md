---
description: |
  [TOPIC] scitex-writer CLI Reference
  [DETAILS] Top-level subcommands of `scitex-writer` — compile, bib, figures, tables, claims, mcp, migration, guidelines, prompts, gui, etc.
tags: [scitex-writer-cli-reference]
---

# CLI Reference

`scitex-writer` is the entry point installed by `pip install scitex-writer`.

## Top-level options

| Flag                | Purpose                                                |
|---------------------|--------------------------------------------------------|
| `-V / --version`    | Show version and exit                                  |
| `--help-recursive`  | Show help for the root and every subcommand            |
| `--json`            | Emit machine-readable JSON output where supported      |
| `-h / --help`       | Show help                                              |

## Compile

| Command                  | Purpose                                          |
|--------------------------|--------------------------------------------------|
| `compile-manuscript`     | Compile the main manuscript to PDF               |
| `compile-supplementary`  | Compile supplementary materials to PDF           |
| `compile-revision`       | Compile a revision letter (response to reviews)  |
| `compile-content`        | Compile raw LaTeX content (file or stdin)        |

## Asset management

| Command     | Purpose                                                       |
|-------------|---------------------------------------------------------------|
| `bib`       | Bibliography management (`.bib` files and entries)            |
| `figures`   | Figure management (image files + caption + label)             |
| `tables`    | Table management (CSV-backed LaTeX tables)                    |

## Project / workflow

| Command            | Purpose                                                |
|--------------------|--------------------------------------------------------|
| `update-project`   | Sync template files; remove pre-2.49 engine copies     |
| `migration`        | Import / export to external platforms (Overleaf)       |
| `export-manuscript`| Export the manuscript as an arXiv-ready tarball        |
| `render-article`   | Article bundle JSON → PDF in a layout profile (`--profile`; see 36_articles-and-layout-profiles.md) |
| `list-article-profiles` | Layout profiles visible here (project > user > built-in) |
| `gui open`         | Open the browser-based editor (auto-starts the server) |
| `gui serve`        | Run the editor server in the foreground                |
| `gui status`       | Report whether the editor server is running            |
| `gui stop`         | Stop the background editor server                      |

## Checks

| Command                 | Purpose                                           |
|-------------------------|---------------------------------------------------|
| `check-references`      | Every `\ref`, `\cite` and `\label` resolves        |
| `check-citation-trust`  | Every cited entry is a real publication           |
| `check-limits`          | Length limits (words or characters), reference cap |
| `check-overflow`        | Content that runs off the page                    |
| `check-pdf-layout FILE` | Lone headings, near-empty pages, squeezed columns  |
| `check-languages`       | Paper against its translations in `languages/`    |
| `check-number-literals` | Numbers typed by hand instead of `\vclaim`        |
| `check-printed-numbers` | Numbers the PDF shows rounded or misread           |
| `check-paper-symlink`   | The `paper` -> `.scitex/writer` link              |
| `clean-artifacts`       | Sweep LaTeX build files (`--dry-run` previews)    |

## Reference / helpers

| Command            | Purpose                                                |
|--------------------|--------------------------------------------------------|
| `mcp`              | MCP (Model Context Protocol) server commands           |
| `guidelines`       | IMRAD writing guidelines for scientific manuscripts    |
| `prompts`          | Action prompts for manuscript workflows (AI2 Asta)     |
| `list-python-apis` | List the public Python API surface                     |
| `show-api`         | Print the public API tree of a Python package          |
| `show-usage`       | Print the long-form usage guide                        |

## Configuration precedence

```
1. Explicit CLI flags
2. ./config.yaml (project-local)
3. ~/.scitex/writer/config.yaml (user-wide)
4. Built-in defaults
```

## Examples

```bash
scitex-writer compile-manuscript
scitex-writer bib add "$(cat citation.bib)"            # one BibTeX entry, as text
scitex-writer figures add 01_results results.png "Main result" --label fig:main
scitex-writer migration import overleaf.zip --output my-paper   # or paper.docx, paper.tex
scitex-writer mcp list-tools -vv
```

See `07_cli-reference.md` for build IDs and the engine's own commands.
