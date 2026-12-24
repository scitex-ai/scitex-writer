# Articles: bundle (content) + layout profile (format)

An application that publishes articles (a research institute's
monthly report, a magazine app, ...) does not typeset them itself.
It hands Writer two things, kept apart on purpose:

- the **article bundle**: WHAT is printed, as one JSON file plus the files it
  names (`scitex-writer.article-bundle/v1`);
- a **layout profile**: HOW it is printed, as a small YAML file
  (`scitex-writer.layout-profile/v1`). Writer's default is `paper`, its
  normal one-column format. A customer's own format, such as a report's magazine
  layout, is a profile the customer's project declares through
  configuration. Writer's code stays the same and the app stays thin.

```
scitex-writer render-article article.json                     # profile from config (default: paper)
scitex-writer render-article article.json --profile magazine  # built-in example
scitex-writer list-article-profiles                           # what is visible here, and the default
```

| Piece | Where |
|---|---|
| Bundle JSON Schema | `src/scitex_writer/article/schema/article-bundle.v1.schema.json` |
| Profile JSON Schema | `src/scitex_writer/article/schema/layout-profile.v1.schema.json` |
| Built-in profiles | `src/scitex_writer/article/profiles/paper.yaml` (default; lists every key), `magazine.yaml` |
| LaTeX class | `src/scitex_writer/article/templates/scitex-article.cls` (XeLaTeX) |
| Sample bundle (JA: 2 sections, full-width table, figure, 4 claims) | `src/scitex_writer/article/examples/sample-ja/` |
| Python API | `scitex_writer.article`: `render`, `validate_bundle`, `load_bundle`, `build_tex`, `resolve_profile`, `list_profiles`, `engine_status` |
| CLI | `scitex-writer render-article <bundle> [--profile NAME\|PATH] [--project-root DIR] [-o PDF] [--source-root DIR] [--tex-only] [--dry-run] [--json]`; `scitex-writer list-article-profiles [--project-root DIR] [--json]` |
| MCP | `writer_article_render(…, profile=, project_root=)`, `writer_article_validate_bundle`, `writer_article_list_profiles` |
| Web API | `POST /api/v1/writer/articles` (`writer.articles.create`): `bundle`, `files`, `profile` (built-in name) or `profile_spec` (inline profile) |

## Choosing the layout: configuration

### Where profile files are found (project overrides user, user overrides package)

1. `<project>/.scitex/writer/profiles/<name>.yaml`
2. `$SCITEX_DIR/writer/profiles/<name>.yaml` (default `~/.scitex/writer/`)
3. the package's built-ins (`paper`, `magazine`)

`<project>` is `--project-root` / `project_root=`. Without it, Writer uses the
git repository that holds the bundle (scitex-config's project-scope walk).

### Which profile is used (scitex-config `PriorityConfig`: direct > config > env > default)

1. **direct**: the `profile` argument (Python `profile=`, CLI `--profile`, MCP
   `profile`, web `profile`/`profile_spec`). Without one, the bundle's
   optional `"profile"` field is used.
2. **config**: `article_profile:` in `<project>/.scitex/writer/config.yaml`,
   else in `$SCITEX_DIR/writer/config.yaml`.
3. **env**: `SCITEX_WRITER_ARTICLE_PROFILE`.
4. **default**: `paper`.

A profile can also be a path to a YAML file (`--profile ./house.yaml`) or an
inline object (Python dict, web `profile_spec`).

### Profiles are small: they inherit

Every profile is laid over the built-in `paper`, which lists every key, so a
profile names only what differs from it. `extends: <name>` lays it over
another profile first. A profile that extends its own name continues the
search one scope down, so a project can tweak the user's or the package's
`magazine`.

A customer's whole format is two small files in the customer's project:

```yaml
# <project>/.scitex/writer/profiles/monthly.yaml
extends: magazine
description: 調査月報
accent_color: "8B1A1A"
running_header: {left: "〇〇経済研究所 {publication}　{issue}"}
citations: {marks: bracket}
```

```yaml
# <project>/.scitex/writer/config.yaml
article_profile: monthly
```

### Profile keys (`paper.yaml` is the reference)

| Key | Meaning |
|---|---|
| `page.paper` | `a4paper` / `a5paper` / `b5paper` / `letterpaper` |
| `page.columns` | `1` / `2` |
| `page.font_size` | `10pt` / `11pt` / `12pt` |
| `page.margins.{top,bottom,left,right}`, `page.column_sep` | lengths (`mm`, `cm`, `pt`, `in`, `em`) |
| `fonts.serif`, `fonts.sans` | OpenType families: body, and headings/captions/tables/header. Japanese families carry Latin glyphs too. |
| `accent_color` | hex RGB used for heads, rules, header and claim markers |
| `headings.numbered`, `headings.rule` | `1.` before section heads; a rule under them |
| `running_header.enabled`, `.left`, `.right`, `.footer` | templates with `{publication}` `{issue}` `{date}` `{title}` `{page}` |
| `floats.full_width` | honour `span: full` (`table*`/`figure*`) in two columns; `false` keeps every float in its column |
| `labels.{ja,en}.{figure,table,source,note,claims}` | 図/表/出典：/注：/根拠一覧 (per bundle language) |
| `citations.marks` | `superscript` (1.10倍^F01) / `bracket` (1.10倍[F01]) / `none` |
| `citations.list` | print the evidence list (claim, source, location, SHA-256) at the end |

The profile schema restricts every value that reaches LaTeX: enums, length
and colour patterns, and font names with no TeX specials. Label text is
escaped.

## The bundle

```
article.json          the bundle
figures/*.png|jpg|pdf figures (paths relative to the bundle directory)
```

```jsonc
{
  "schema": "scitex-writer.article-bundle/v1",   // required, constant
  "lang": "ja",                                  // "ja" (default) | "en": picks the profile's labels
  "profile": "magazine",                         // optional: preferred layout profile (see precedence)
  "category": "静岡県の経済指標",
  "title": "県内景気は持ち直しの動き",              // required
  "subtitle": "2026年11月の主要指標から",
  "lead": "…{{claim:F01}}…",
  "issue": {"publication": "調査月報", "number": "2027年1月号", "date": "2027-01"},  // required; date YYYY-MM[-DD]
  "authors": [{"org": "一般財団法人 〇〇経済研究所", "role": "調査部", "name": "…"}],
  "sections": [{"heading": "雇用", "body": "<markdown subset>"}],          // required, >= 1
  "tables":  [{ "id": "T1", "caption": "…", "span": "full",               // full (default) | column
                "columns": [{"label": "指標", "align": "l"}, {"label": "最新値", "align": "r"},
                            {"label": "備考", "width": "40mm"}],
                "rows": [["有効求人倍率", {"claim": "F01"}, "…"]],        // cell: text | number | null | {"text"?, "claim"?}
                "source": "静岡労働局 …", "note": "…" }],
  "figures": [{ "id": "G1", "file": "figures/production.png", "sha256": "<64 hex>",
                "caption": "…", "span": "column", "width": 0.95, "source": "…", "note": "…" }],
  "claims":  [{ "id": "F01", "label": "有効求人倍率 2026年11月",
                "value": "1.10", "display": "1.10", "unit": "倍",
                "source": { "file": "data/indicators.csv", "sha256": "<64 hex>",
                            "location": {"row": {"id": "jobs_ratio"}, "column": "value"},
                            "publisher": "静岡労働局", "title": "…" } }]
}
```

Ids (`claims`, `tables`, `figures`) share one namespace:
`^[A-Za-z][A-Za-z0-9_-]{0,63}$`.

**Value precision.** A claim prints as `display` (default `str(value)`)
followed by `unit`. JSON numbers lose trailing zeros (`1.10` becomes `1.1`),
so when the printed precision matters, give `value` as a string or set
`display`.

**`location`** says where the claim's value sits in its source. It uses
scitex-clew's `source_keys` syntax: `{"sheet", "cell"}`, `{"page", ...}`,
`{"pointer": "/a/b"}` or `{"row": <int | {col: value}>, "column": "<name>"}`.

### Markdown subset (`lead`, section `body`, captions, cells, source/note)

| Syntax | Result |
|---|---|
| blank line | new paragraph |
| `### Heading` (`#`–`####`) | unnumbered sub-heading |
| `- item` / `1. item` | itemize / enumerate |
| `**bold**` | bold |
| `{{claim:F01}}` | the claim's value + unit, with its marker |
| `97.8[F03]` | a marker after a number the text already prints. Only ids that are claims count; any other `[word]` stays text. |
| `{{table:T1}}` / `{{figure:G1}}` on a line of its own | the float goes here; a float the text never names goes after the last section |

Everything else is text. LaTeX special characters are escaped, so a bundle
cannot inject TeX.

## Saving changed text

The application that made a bundle owns it. Writer never writes into the
application's files: it sends the changed texts and the application answers.
Shape: `schema/article-bundle-save.v1.schema.json`.

```jsonc
// Writer -> application
{"schema": "scitex-writer.article-bundle-save/v1", "kind": "request",
 "bundle_id": "2027-01/overview", "base_version": "v3",
 "changes": [{"item": "sections/0", "text": "…{{claim:F01}}…"}]}   // lead | sections/<i>; the whole new text
```

| Answer (`kind`) | Meaning | Carries |
|---|---|---|
| `saved` | a new version was made, the base version stays | `version`, `removed_claims` (empty for none), `message`? |
| `refused` | nothing was saved | `problems`: `item`, `token` (the number as written, or null), `reason` |
| `conflict` | the base version is no longer current, nothing was saved | `current_version`, `reason` |
| `forbidden` | this user may not edit this bundle | `reason` |

- All changes of a request are saved, or none.
- **The application decides, on the server, on every save**: that the user may
  edit, that the base version is current, and that the sourced numbers are
  unchanged. A number locked in the editor is a convenience, not a check.
- The request does not name the user. The host passes the signed-in user.
- The application answers `saved` only if the resulting bundle passes
  `validate_bundle`. The contract itself lets an empty text or an unknown
  `{{claim:X}}` through; it would only fail later, at typesetting.
- Lengths and counts are limited in the schema (a text: 200,000 characters).
- Deleting a sourced number is allowed. Its evidence goes with it, so
  `removed_claims` is required and the user is told.
- `reason` and `message` are plain sentences, shown as text and never as HTML.
- `validate_save_request`, `validate_save_answer` and `removed_claims` in
  `scitex_writer.article` check the shape and compute the removed numbers.

### Opening a bundle in Writer

An application registers one object. Writer never imports or names it.

```toml
[project.entry-points."scitex_writer.article_sources"]
my-app = "my_app.writer:SOURCE"
```

```python
from scitex_writer.article import OpenBundle

class Source:
    def open(self, project, user, bundle_id):
        # None: not there, or not this user's. Writer never tells the two apart.
        return OpenBundle(bundle, version="v3", can_edit=True, pdf_url="/my-app/v3.pdf")

    def save(self, project, user, request):   # leave it out: read-only
        return {"schema": "scitex-writer.article-bundle-save/v1", "kind": "saved",
                "version": "v4", "removed_claims": []}
```

The page is `article/?source=my-app&bundle=<id>` under Writer's address, on a
host only (standalone has no signed-in user). It leaves LaTeX projects alone.

- `project` and `user` are the host's. Login, CSRF and access to the project
  are checked before the application is asked.
- `pdf_url` must be a path on the same site.
- Before a save that takes sourced numbers out, Writer asks the user, on the
  server: without the agreement nothing is sent to the application.
- If the application fails while saving, or answers in a wrong form, the user is
  told that it is not known whether the text was saved. Details are only logged.
- Two applications with the same name: neither is used.
- On a conflict the user's text stays, beside the current version. No merging.

## Outputs (Python / CLI / MCP)

`render(bundle, output=None, *, base_dir=None, source_root=None, profile=None, project_root=None, tex_only=False, timeout=180)`
writes these files next to the PDF (default `<bundle dir>/<bundle stem>.pdf`):

| File | Content |
|---|---|
| `<stem>.pdf` | the article |
| `<stem>.tex` | a self-contained source with the class embedded (`filecontents*`); `latexmk -pdfxe <stem>.tex` next to `figures/` rebuilds it |
| `figures/fig-NN.*` | the staged figures |
| `<stem>.pdf-anchors.json` | `scitex-writer.pdf-anchors/v1`: where each claim is printed (Live Paper) |
| `<stem>.claims.json` | `scitex-clew.claims/v1` rows, with `source_keys: {".": location}` and `anchor` |

It returns `{"success", "pdf", "tex", "anchors", "claims", "profile":
{"name", "source"}, "message"}`. On failure it also returns `error_kind`
(`invalid_bundle`, `invalid_profile`, `stale_source`, `engine_unavailable`,
`compile_failed`) and `problems`. With `source_root`, Writer re-hashes every
claim source under that directory first and refuses a render whose sources
changed.

## Web API

`POST /api/v1/writer/articles` (`writer.articles.create`, 202 + Job). The
request takes `bundle` (object), `files` (`[{path, content_base64}]`, one per
figure; each must match its `sha256`), and either `profile` (a **built-in**
name) or `profile_spec` (an inline profile, which may `extends` a built-in).
The server has no project or user scope for a remote caller, so it searches
neither.

The source is built in the web process, with no TeX run. It is then queued on
the same sandboxed pool as `writer.compiles.create`, with
`program: xelatex`. Poll `writer.jobs.get` and fetch the PDF with
`writer.compiles.get`. The worker image needs `xelatex` and the profile's
fonts.

## Requirements

Rendering locally uses Writer's confined content compile
(`scitex_writer.compile.content`: latexmk + XeLaTeX, no shell escape). It
needs:

- `latexmk`
- `xelatex` (texlive-xetex)
- texlive-latex-extra (titlesec, fancyhdr, enumitem, stfloats, caption)
- the profile's fonts (default `fonts-noto-cjk`)

`engine_status()` lists anything that is missing. Without an engine, Writer
still writes the `.tex` and returns `engine_unavailable`.
