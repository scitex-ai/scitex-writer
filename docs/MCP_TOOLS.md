# SciTeX Writer MCP Tools

Model Context Protocol tools for AI agent integration.

```bash
scitex-writer mcp list-tools    # List all tools
scitex-writer mcp start         # Start MCP server (stdio)
scitex-writer mcp doctor        # Health check
scitex-writer mcp install       # Show Claude Desktop config guide
```

## Tools by Module

### bib (7 tools)
| Tool | Description |
|------|-------------|
| `writer_apply_citation_style` | Set the active `\bibliographystyle` in `bibliography.tex` |
| `writer_bib_add` | Add a BibTeX entry to a bibliography file |
| `writer_bib_get` | Get a specific BibTeX entry by citation key |
| `writer_bib_list_entries` | List all BibTeX entries in the project or specific file |
| `writer_bib_list_files` | List all bibliography files in the project |
| `writer_bib_merge` | Merge all .bib files into one, with optional deduplication |
| `writer_bib_remove` | Remove a BibTeX entry by citation key |

### checks (11 tools)
| Tool | Description |
|------|-------------|
| `writer_checks_caption_footnote` | Lint: flag `\footnote`/`\footnotetext` inside a `\caption{}` |
| `writer_checks_float_order` | Audit float (figure/table) numbering order |
| `writer_checks_languages` | Compare a paper with its translations under `languages/<lang>/`, paragraph by paragraph |
| `writer_checks_limits` | Validate per-section length limits (words; characters for a Japanese text) + the reference cap (`limits:` block) |
| `writer_checks_media_provenance` | Verify manuscript media are symlinks chained to the producing code |
| `writer_checks_number_literals` | Report numbers typed by hand into the manuscript text |
| `writer_checks_printed_numbers` | List numbers that the PDF shows differently from the text |
| `writer_checks_overflow` | Detect off-page content (wide tables/figures, over-tall pages) |
| `writer_checks_paper_symlink` | Detect / repair drift in the `paper` -> `.scitex/writer` symlink |
| `writer_checks_ref_integrity` | Pre-compile reference-integrity gate over all four reference classes |
| `writer_checks_references` | Check all LaTeX `\ref{}` / `\cite{}` resolve correctly |

### claim (8 tools)
| Tool | Description |
|------|-------------|
| `writer_claim_add` | Register a claim in the scitex-clew store (statistic, value, sentence, citation, figure, table); optional source_keys/tolerance for the value-vs-source check |
| `writer_claim_add_many` | Register (or update) many claims at once |
| `writer_claim_check_values` | Re-read located claim values from their source files and report mismatches |
| `writer_claim_format` | Render a claim as a formatted string (nature/apa/plain style) |
| `writer_claim_get` | Get details for a single claim |
| `writer_claim_list` | List all claims with clew status, provenance pointers and previews |
| `writer_claim_remove` | Retire a claim (clew supersede; kept for audit) |
| `writer_claim_render` | Generate claims_rendered.tex from the clew store for LaTeX compilation |

### compile (8 tools)
| Tool | Description |
|------|-------------|
| `writer_clean_artifacts` | Sweep LaTeX build artefacts for a document type |
| `writer_compile_archive` | Snapshot the compiled outputs into the versions directory |
| `writer_compile_content` | Compile raw LaTeX content to PDF with color modes |
| `writer_compile_diff` | Build the version-diff PDF: git history -> latexdiff -> latexmk |
| `writer_compile_manuscript` | Compile manuscript to PDF; `language` ("ja") builds `languages/ja/` |
| `writer_compile_revision` | Compile revision document to PDF with change tracking |
| `writer_compile_supplementary` | Compile the supplement to PDF; `language` ("ja") builds `languages/ja/` |
| `writer_count_words` | Count words (a Japanese text: characters) + figure/table elements per section and write count files |

### article (3 tools)
| Tool | Description |
|------|-------------|
| `writer_article_list_profiles` | Layout profiles visible from a project (project > user > built-in) |
| `writer_article_render` | Typeset an article bundle (`scitex-writer.article-bundle/v1`) to PDF in a layout profile (`profile`, `project_root`) — see 06_SPEC_ARTICLE_BUNDLE.md |
| `writer_article_validate_bundle` | Validate an article bundle (schema + cross references) |

### export (1 tool)
| Tool | Description |
|------|-------------|
| `writer_export_manuscript` | Export manuscript for arXiv submission |

### figures (7 tools)
| Tool | Description |
|------|-------------|
| `writer_figures_add` | Add a figure (copy image + create caption) to the project |
| `writer_figures_archive` | Move a figure to legacy/ instead of deleting |
| `writer_figures_convert` | Convert figure between formats (e.g., PDF to PNG) |
| `writer_figures_list` | List all figures in a writer project |
| `writer_figures_pdf_to_images` | Render PDF pages as images |
| `writer_figures_remove` | Remove a figure (image + caption) |
| `writer_figures_render` | Run the figure pipeline: image sources -> JPG -> gathered FINAL.tex |

### guidelines (3 tools)
| Tool | Description |
|------|-------------|
| `writer_guidelines_build` | Build editing prompt by combining guideline with draft text |
| `writer_guidelines_get` | Get IMRAD writing guideline for a manuscript section |
| `writer_guidelines_list_sections` | List available IMRAD writing guideline sections |

### languages (2 tools)

| Tool | Description |
|------|-------------|
| `writer_languages_list_changes` | List what people changed in a language and the original (SSOT) lacks |
| `writer_languages_mark_in_step` | Say that a text of a language and the original mean the same now |

### migration (2 tools)
| Tool | Description |
|------|-------------|
| `writer_migration_from_overleaf` | Import a finished paper (Overleaf ZIP, .docx, .tex) into a new project |
| `writer_migration_to_overleaf` | Export a scitex-writer project as an Overleaf-compatible ZIP |

### project (4 tools)
| Tool | Description |
|------|-------------|
| `writer_project_clone` | Create a new LaTeX manuscript project from template |
| `writer_project_get_pdf` | Get path to compiled PDF for a document type |
| `writer_project_info` | Get writer project structure and status information |
| `writer_project_list_document_types` | List available document types in a writer project |

### prompts (1 tool)
| Tool | Description |
|------|-------------|
| `writer_prompts_generate_asta` | Generate AI2 Asta prompt for finding related papers or collaborators |

### comments (2 tools)
| Tool | Description |
|------|-------------|
| `writer_comments_read` | Read the open comments of a paper on a site, with their answers |
| `writer_comments_answer` | Answer a comment on a site, and say that it is dealt with |

### sections (3 tools)

| Tool | Description |
|------|-------------|
| `writer_sections_read` | Read a section on a site as all who write in it have it now |
| `writer_sections_write` | Type words into a section on a site while people write in it |
| `writer_sections_propose` | Propose a change that a person sees in colour and takes or not |

### skills (2 tools)
| Tool | Description |
|------|-------------|
| `writer_skills_get` | Get the content of a specific skill page |
| `writer_skills_list` | List available skill pages |

### tables (7 tools)
| Tool | Description |
|------|-------------|
| `writer_tables_add` | Add a new table (CSV + caption) to the project |
| `writer_tables_archive` | Move a table to legacy/ instead of deleting |
| `writer_tables_csv_to_latex` | Convert CSV file to LaTeX table format |
| `writer_tables_latex_to_csv` | Convert LaTeX table to CSV format |
| `writer_tables_list` | List all tables in a writer project |
| `writer_tables_remove` | Remove a table (CSV + caption) from the project |
| `writer_tables_render` | Run the table pipeline: CSV/XLSX -> LaTeX tables -> gathered FINAL.tex |

### update (1 tool)
| Tool | Description |
|------|-------------|
| `writer_update_project` | Overwrite the template files (styles, `base.tex`, `Makefile`) with the installed version, preserving user content; applies at once, `dry_run=True` previews |

## Claude Desktop Configuration

Add to `~/.config/Claude/claude_desktop_config.json` (Linux) or `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS):

```json
{
  "mcpServers": {
    "scitex-writer": {
      "command": "scitex-writer",
      "args": ["mcp", "start"]
    }
  }
}
```
