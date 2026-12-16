# Article bundle (`scitex-writer.article-bundle/v1`) and the magazine template

An application that publishes articles (SERI 調査月報 pages such as
「静岡県の経済指標」, the SERI Magazine app, ...) does not typeset them itself.
It writes an **article bundle** — one JSON file plus the files it names — and
Writer renders it with the shared **scitex-magazine** template:

```
scitex-writer render-article article.json            # -> article.pdf
```

| Piece | Where |
|---|---|
| JSON Schema (single source of truth for the shape) | `src/scitex_writer/magazine/schema/article-bundle.v1.schema.json` |
| Template (XeLaTeX class) | `src/scitex_writer/magazine/templates/scitex-magazine.cls` |
| Sample bundle (JA: 2 sections, full-width table, figure, 4 claims) | `src/scitex_writer/magazine/examples/sample-ja/` |
| Python API | `scitex_writer.magazine` (`render_article`, `validate_bundle`, `build_tex`, `load_bundle`, `engine_status`) |
| CLI | `scitex-writer render-article <bundle> [-o PDF] [--source-root DIR] [--tex-only] [--dry-run] [--json]` |
| MCP | `writer_magazine_render_article`, `writer_magazine_validate_bundle` |

## Bundle layout

```
article.json          the bundle
figures/*.png|jpg|pdf figures (paths relative to the bundle directory)
```

Claim source files may live anywhere; give `--source-root` (or
`source_root=`) to have Writer re-hash each one before rendering and refuse a
stale bundle (`error_kind: "stale_source"`).

## Fields

```jsonc
{
  "schema": "scitex-writer.article-bundle/v1",   // required, constant
  "lang": "ja",                                  // "ja" (default) | "en": labels 出典/注/根拠一覧/図/表
  "category": "静岡県の経済指標",                  // kicker above the title
  "title": "県内景気は持ち直しの動き",              // required
  "subtitle": "2026年11月の主要指標から",
  "lead": "…{{claim:F01}}…",                      // full-width lead under the title (markdown subset)
  "issue": {                                     // required: running header
    "publication": "調査月報", "number": "2027年1月号", "date": "2027-01"   // date: YYYY-MM or YYYY-MM-DD
  },
  "authors": [{"org": "一般財団法人 静岡経済研究所", "role": "調査部", "name": "…"}],  // name or org required
  "sections": [{"heading": "雇用", "body": "<markdown subset>"}],          // required, >= 1
  "tables":  [{ "id": "T1", "caption": "…", "span": "full",               // full (table*, default) | column
                "columns": [{"label": "指標", "align": "l"}, {"label": "最新値", "align": "r"},
                            {"label": "備考", "width": "40mm"}],          // width => wrapping column
                "rows": [["有効求人倍率", {"claim": "F01"}, "…"]],        // cell: text | number | null | {"text"?, "claim"?}
                "source": "静岡労働局 …", "note": "…" }],                 // 出典 / 注 lines
  "figures": [{ "id": "G1", "file": "figures/production.png", "sha256": "<64 hex>",
                "caption": "…", "span": "column", "width": 0.95,          // column (default) | full (figure*)
                "source": "…", "note": "…" }],
  "claims":  [{ "id": "F01", "label": "有効求人倍率 2026年11月",
                "value": "1.10", "display": "1.10", "unit": "倍",
                "source": { "file": "data/indicators.csv", "sha256": "<64 hex>",
                            "location": {"row": {"id": "jobs_ratio"}, "column": "value"},
                            "publisher": "静岡労働局", "title": "…" } }],
  "style": { "fonts": {"serif": "Noto Serif CJK JP", "sans": "Noto Sans CJK JP"},
             "claim_marks": "superscript",       // superscript (default) | none
             "claims_list": true }               // print the 根拠一覧 at the end
}
```

Ids (`claims`, `tables`, `figures`) share one namespace: `^[A-Za-z][A-Za-z0-9_-]{0,63}$`.

**Value precision.** The printed text of a claim is `display` (default
`str(value)`), followed by `unit`. JSON numbers lose trailing zeros
(`1.10` → `1.1`), so give `value` as a string or set `display` whenever the
printed precision matters.

**`location`** is the claim's locator in its source, in scitex-clew's
`source_keys` syntax: `{"sheet", "cell"}` (xlsx), `{"page", ...}` (PDF),
`{"pointer": "/a/b"}` (JSON/YAML, RFC 6901) or `{"row": <int | {col: value}>,
"column": "<name>"}` (CSV).

## Markdown subset (`lead`, section `body`, captions, cells, source/note)

| Syntax | Result |
|---|---|
| blank line | new paragraph |
| `### Heading` (`#`–`####`) | unnumbered sub-heading |
| `- item` / `1. item` | itemize / enumerate |
| `**bold**` | bold |
| `{{claim:F01}}` | the claim's value + unit, with its marker (`1.10倍^F01`) |
| `97.8[F03]` | marker after a number the text already prints (SERI's `[Fxx]` style); only ids that are claims — any other `[word]` stays text |
| `{{table:T1}}` / `{{figure:G1}}` on a line of its own | place the float here; floats never named are placed after the last section |

Everything else is text: LaTeX special characters are escaped, so a bundle
cannot inject TeX.

## What the template does

- A4, 10 pt, two columns (17 mm margins, 7 mm gutter); XeLaTeX + fontspec with
  Japanese OpenType fonts (Noto Serif CJK JP body, Noto Sans CJK JP
  headings/captions/tables by default), Japanese line breaking by XeTeX's ICU
  breaker (`\XeTeXlinebreaklocale "ja"`) — no xeCJK/luatexja needed.
- Full-width title block (category, title, subtitle, authors/org, lead).
- Running header: publication + issue number (left), issue date (right);
  page number centred in the footer.
- Numbered section heads with an accent rule; 図/表 captions (tables above,
  figures below) and a `出典：` (`Source:`) line, plus an optional `注：` line,
  under every float that has `source`/`note`.
- Full-width floats are `table*`/`figure*`, placed at the bottom of the page
  they are called on when they fit (stfloats), else on a later page.
- Every claim is printed with `\magclaim{id}{text}` (or `\magclaimref{id}`)
  — a superscript marker linking to its entry in the 根拠一覧 (label, value,
  publisher, file, location, SHA-256 prefix). Its position is written to the
  `.aux` with the same `\v@claimpos` records as Writer's `\vclaim`.

## Outputs

`render_article(bundle, output=None, *, base_dir=None, source_root=None, fonts=None, tex_only=False, timeout=180)`
writes, beside the PDF (default `<bundle dir>/<bundle stem>.pdf`):

| File | Content |
|---|---|
| `<stem>.pdf` | the article |
| `<stem>.tex` | self-contained source: the class is embedded (`filecontents*`), so `latexmk -pdfxe <stem>.tex` next to `figures/` rebuilds it |
| `figures/fig-NN.*` | the staged figures the `.tex` includes |
| `<stem>.pdf-anchors.json` | `scitex-writer.pdf-anchors/v1` — page + box of every claim (Writer's `emit_claim_anchors.py`, the Live Paper contract) |
| `<stem>.claims.json` | `scitex-clew.claims/v1` rows (`claim_id`, `file_path`, `claim_type: "value"`, `claim_value`, `value`, `unit`, `source_file`, `source_hash`, `source_keys: {".": location}`, `anchor`) |

It returns `{"success", "pdf", "tex", "anchors", "claims", "message"}`; on
failure also `error_kind` (`invalid_bundle`, `stale_source`,
`engine_unavailable`, `compile_failed`) and `problems`.

## Requirements

The compile is Writer's confined content compile (`scitex_writer.compile.content`,
latexmk + XeLaTeX, no shell escape). Needed on the machine: `latexmk`,
`xelatex` (texlive-xetex), texlive-latex-extra (titlesec, fancyhdr, enumitem,
stfloats, caption) and the fonts (`fonts-noto-cjk`). `engine_status()` lists
what is missing; without an engine the `.tex` is still written and the result
is `engine_unavailable`. `--tex-only` skips the compile on purpose.
