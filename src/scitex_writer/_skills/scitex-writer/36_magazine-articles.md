---
description: |
  [TOPIC] Magazine articles
  [DETAILS] Render an article bundle (scitex-writer.article-bundle/v1 JSON — title, issue, authors, markdown sections, claim-cited tables, hashed figures, claims with value/unit/source file/location/SHA-256) to a Japanese A4 two-column magazine PDF with the scitex-magazine class; writes .tex, pdf-anchors.json and clew claims.json beside it.
tags: [scitex-writer-magazine-articles]
---

# Magazine articles (`render-article`)

Apps (SERI 調査月報, SERI Magazine) hand Writer content; Writer typesets it.
Full spec: `docs/06_SPEC_ARTICLE_BUNDLE.md`. Sample:
`src/scitex_writer/magazine/examples/sample-ja/article.json`.

```bash
scitex-writer render-article article.json                     # -> article.pdf (+ .tex, .pdf-anchors.json, .claims.json)
scitex-writer render-article article.json --source-root PROJ  # re-hash every claim source; refuse stale
scitex-writer render-article article.json --dry-run --json    # validate only
scitex-writer render-article article.json --tex-only          # no TeX engine needed
```

```python
import scitex_writer as sw
sw.magazine.validate_bundle(sw.magazine.load_bundle("article.json"), "bundle_dir")  # [] = valid
sw.magazine.render_article("article.json", "out/2027-01.pdf", source_root="PROJ")
```

MCP: `writer_magazine_render_article(bundle_path, output_pdf=None, source_root=None, tex_only=False)`,
`writer_magazine_validate_bundle(bundle_path)`.

## Writing the bundle

- Every number that comes from data is a **claim** (`id`, `value`, `unit`,
  `source.file`, `source.sha256`, `source.location`). Print it with
  `{{claim:F01}}` (value + unit come from the claim) or put `[F01]` after a
  number the text already prints. Table cells cite with `{"claim": "F01"}`.
- Give `value` as a string (or set `display`) when trailing zeros matter:
  JSON `1.10` is read as `1.1`.
- Place floats with `{{table:T1}}` / `{{figure:G1}}` on their own line;
  `span: "full"` = across both columns (tables default full, figures column).
- Figures need `sha256`; paths are relative to the bundle and may not leave it.

Needs latexmk + XeLaTeX + texlive-latex-extra + Noto CJK JP fonts;
`sw.magazine.engine_status()` lists what is missing (result
`error_kind: "engine_unavailable"`, `.tex` still written).
