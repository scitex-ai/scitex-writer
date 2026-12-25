---
description: |
  [TOPIC] CLI Reference
  [DETAILS] CLI commands for scitex-writer..
tags: [scitex-writer-cli-reference]
---

# CLI Reference

```bash
scitex-writer compile-manuscript -p PROJECT   # Compile manuscript
scitex-writer compile-supplementary          # Compile supplementary
scitex-writer compile-revision               # Compile revision

scitex-writer export-manuscript [PROJECT]    # arXiv-ready tarball
scitex-writer migration export [PROJECT]     # ZIP for Overleaf

scitex-writer bib add ENTRY                  # Add one BibTeX entry (its text)
scitex-writer bib list-entries               # List entries

scitex-writer mcp start                      # Start MCP server
scitex-writer mcp doctor                     # Diagnose MCP setup

scitex-writer skills list                    # List skills
scitex-writer skills get NAME                # Print one skill page
```

## The engine's `compile.sh` subcommands

The engine ships in the installed package, never in the project. Run it
against the project in the current directory:

```bash
ENGINE=$(python -c "from scitex_writer.workspace_layout import engine_root; print(engine_root())")
run() { SCITEX_WRITER_PROJECT_ROOT=$PWD bash "$ENGINE/compile.sh" "$@"; }

run manuscript                               # (also -m) compile manuscript
run supplementary                            # (also -s) compile supplementary
run revision                                 # (also -r) compile revision

run builds [-n N]                            # list recent build IDs (#77)
run show <BUILD_ID>                          # show metadata for one build
```

Each compile stamps a 6-char build ID into the PDF `/Info` dictionary
(`pdfsubject=build:XXXXXX`) and records it in
`.scitex/writer/runtime/builds/builds.json`. Verify on any PDF via
`pdfinfo manuscript.pdf | grep Subject`.
