---
description: |
  [TOPIC] Bibliography
  [DETAILS] BibTeX management — add, list, merge and remove bibliography entries.
tags: [scitex-writer-bibliography]
---

# Bibliography

MCP tools for bibliography management:

| Tool | Description |
|------|-------------|
| `writer_bib_add` | Add a BibTeX entry |
| `writer_bib_get` | Get entry by key |
| `writer_bib_list_entries` | List all entries |
| `writer_bib_remove` | Remove an entry |
| `writer_bib_list_files` | List .bib files |
| `writer_bib_merge` | Merge multiple .bib files |

```bash
scitex-writer bib add "$(cat citation.bib)"     # one BibTeX entry, as text
scitex-writer bib list-entries
scitex-writer bib merge
```

## Project bibliography contract (Writer <-> Scholar)

- **Project bibliography** = `00_shared/bib_files/*.bib`. Compile merges every
  file there into `bibliography.bib` (deduplicated), so any entry in any file
  resolves. `bib add` appends to `custom.bib` unless another file is named; the
  editor's Cite panel appends to `bibliography.bib`.
- **Scholar project collection** = `<user library>/<project>/<link> -> ../MASTER/<id>`.
  Scholar's Save with a project selected files the paper there. The user
  library is `<user home>/.scitex/scholar/library` (hub: the host's
  `SCITEX_USER_HOME_PROVIDER`; local: `~`). The collection name is the
  project slug (hub id `owner/slug` -> `slug`; local: the project root's name).
- **Editor Cite panel**: lists bibliography entries plus collection papers not
  yet in the bibliography. Clicking a card inserts `\cite{key}` at the cursor;
  for a collection paper, Writer first appends its entry to `bibliography.bib`
  (key `<FamilyName><Year>`, reused when an entry with the same DOI exists).
- **Enrich** runs `scitex-scholar bibtex enrich --bibtex 00_shared/bib_files/bibliography.bib --project <slug>`
  (metadata only, no browser; the .bib is never rewritten).
- No response or message carries a server path.
