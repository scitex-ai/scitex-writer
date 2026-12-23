---
description: |
  [TOPIC] Articles and layout profiles
  [DETAILS] Render an article bundle (scitex-writer.article-bundle/v1 JSON — content: title, issue, sections, claim-cited tables, hashed figures, claims with value/unit/source/location/SHA-256) in a layout profile (YAML — format: columns, paper, fonts, headings, running header, full-width floats, caption/出典 labels, citation style). Default profile `paper`; built-in `magazine`; a customer's format is a YAML in <project>/.scitex/writer/profiles selected by config. Same selection from Python, CLI, MCP and web API.
tags: [scitex-writer-articles-and-layout-profiles]
---

# Articles and layout profiles (`render-article`)

The bundle is the content and the profile is the format. Writer's default
profile is `paper`. A customer's format, such as a report's magazine page, is a
small YAML file in the customer's project, so the app stays thin. Full spec:
`docs/06_SPEC_ARTICLE_BUNDLE.md`. Sample bundle:
`src/scitex_writer/article/examples/sample-ja/article.json`.

```bash
scitex-writer render-article article.json                      # profile from config, default paper
scitex-writer render-article article.json --profile magazine   # or a YAML path
scitex-writer render-article article.json --project-root PROJ --source-root PROJ
scitex-writer render-article article.json --dry-run --json     # validate only
scitex-writer list-article-profiles --project-root PROJ        # * marks the default
```

```python
import scitex_writer as sw
sw.article.render("article.json", "out/2027-01.pdf", profile="magazine")
sw.article.resolve_profile(project_root="PROJ")          # the profile that would be used
sw.article.list_profiles("PROJ")
```

- MCP: `writer_article_render(bundle_path, output_pdf, profile, project_root, source_root, tex_only)`,
  `writer_article_validate_bundle`, `writer_article_list_profiles`.
- Web: `POST /api/v1/writer/articles` with `bundle`, `files`, and `profile`
  (a built-in) or `profile_spec` (inline). Remote callers get only the
  built-in profiles plus whatever they send inline.

## A customer format = two small files in the customer's project

```yaml
# <project>/.scitex/writer/profiles/monthly.yaml   (inherits every other key)
extends: magazine
accent_color: "8B1A1A"
citations: {marks: bracket}
```

```yaml
# <project>/.scitex/writer/config.yaml
article_profile: monthly
```

Precedence for the profile file: project, then user (`$SCITEX_DIR/writer`),
then package. Precedence for the profile name: the `profile` argument, then
the bundle's `"profile"`, then `article_profile` in config (project, then
user), then `SCITEX_WRITER_ARTICLE_PROFILE`, then `paper`. Every key a
profile can set is listed in `article/profiles/paper.yaml`.

## Writing the bundle

- Every number that comes from data is a **claim**. Print it with
  `{{claim:F01}}`, or put `[F01]` after a number the text already prints.
  Table cells cite a claim with `{"claim": "F01"}`.
- JSON `1.10` reads back as `1.1`. Give `value` as a string, or set
  `display`, whenever trailing zeros matter.
- Place a float with `{{table:T1}}` / `{{figure:G1}}` on a line of its own.
  `span: "full"` only takes effect in a two-column profile that has
  `floats.full_width: true`.

Rendering needs latexmk, XeLaTeX, texlive-latex-extra and the profile's
fonts. `sw.article.engine_status()` lists what is missing.
