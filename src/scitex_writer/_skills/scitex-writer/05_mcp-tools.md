---
description: |
  [TOPIC] MCP Tools
  [DETAILS] MCP tools for AI agents — manuscript compilation, bibliography, figures, tables, claims..
tags: [scitex-writer-mcp-tools]
---

# MCP Tools

The tools used most; `scitex-writer mcp list-tools` prints all of them.

| Tool | Description |
|------|-------------|
| `writer_compile_manuscript` | Compile manuscript to PDF |
| `writer_compile_content` | Compile content sections |
| `writer_compile_supplementary` | Compile supplementary |
| `writer_compile_revision` | Compile revision |
| `writer_compile_diff` | PDF of the changes between two versions |
| `writer_count_words` | Count words (Japanese: characters), figures and tables per section |
| `writer_figures_add` | Add figure |
| `writer_figures_list` | List figures |
| `writer_figures_remove` | Remove figure |
| `writer_figures_archive` | Move a figure to `legacy/` instead of deleting it |
| `writer_figures_render` | Run the figure pipeline |
| `writer_tables_add` | Add table |
| `writer_tables_list` | List tables |
| `writer_tables_remove` | Remove table |
| `writer_tables_archive` | Move a table to `legacy/` instead of deleting it |
| `writer_tables_render` | Run the table pipeline |
| `writer_bib_add` | Add bibliography entry |
| `writer_bib_get` | Get bibliography entry |
| `writer_bib_list_entries` | List bibliography |
| `writer_bib_remove` | Remove bibliography entry |
| `writer_bib_list_files` | List .bib files |
| `writer_bib_merge` | Merge bibliography files |
| `writer_claim_add` | Register claim in the scitex-clew store |
| `writer_claim_get` | Get claim |
| `writer_claim_list` | List claims |
| `writer_claim_remove` | Remove claim |
| `writer_claim_render` | Render claims to LaTeX |
| `writer_claim_format` | Format claim |
| `writer_claim_check_values` | Compare claim values with their source files |
| `writer_export_manuscript` | Export for submission |
| `writer_article_render` | Article bundle → PDF in a layout profile (default `paper`; `magazine`; project-local) |
| `writer_article_validate_bundle` | Validate an article bundle |
| `writer_article_list_profiles` | Layout profiles visible from a project |
| `writer_migration_to_overleaf` | Export to Overleaf |
| `writer_migration_from_overleaf` | Import a finished paper: Overleaf ZIP, `.docx`, `.tex` |
| `writer_project_clone` | Create a project from the template |
| `writer_project_get_pdf` | Get compiled PDF |
| `writer_project_info` | Get project info |
| `writer_update_project` | Overwrite the template files (styles, `base.tex`, `Makefile`) with the installed version. Applies at once; `dry_run=True` previews |
| `writer_guidelines_get` | Writing guideline for one section |
| `writer_prompts_generate_asta` | AI2 Asta prompt for related papers or collaborators |
| `writer_tables_csv_to_latex` | CSV to LaTeX table |
| `writer_tables_latex_to_csv` | LaTeX table to CSV |
| `writer_figures_pdf_to_images` | PDF to image conversion |
| `writer_checks_references` | Validate `\ref{}` / `\cite{}` / `\label{}` before compile (issue #45) |
| `writer_checks_float_order` | Validate — or `fix=True` renumber — figure/table reference order (issue #44) |
