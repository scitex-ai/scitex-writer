---
description: |
  [TOPIC] scitex-writer — Environment Variables
  [DETAILS] Environment variables read by scitex-writer at import / runtime.
tags: [scitex-writer-env-vars]
---

# scitex-writer — Environment Variables

## Paths & output

The project is chosen with `-p/--project` or the current directory;
`SCITEX_WRITER_PROJECT_ROOT` does it when the engine's `compile.sh` is called directly.

| Variable | Purpose | Default | Type |
|---|---|---|---|
| `SCITEX_WRITER_GUIDELINE_DIR` | Directory with custom writing guidelines, Markdown files named `<section>.md` (e.g. `abstract.md`). | bundled | path |
| `SCITEX_WRITER_PROMPT_DIR` | Directory with custom Asta prompts, `asta_related.md` and `asta_coauthors.md`. | bundled | path |

## Compilation

| Variable | Purpose | Default | Type |
|---|---|---|---|
| `SCITEX_WRITER_COMPILE_OFF` | Turns compiling off on a server. Any value except `0`, `false`, `no` and `off` does so: every compile is refused before an engine starts (reason `turned-off`, exit code 69), and the editor shows a notice instead of its compile buttons. Existing PDFs stay. Read at each compile. | unset (compiling works) | bool |
| `SCITEX_WRITER_COMPILE_SLOTS` | A server can compile in separate containers. Folders separated by `:`, each shared with one worker container (`python3 -I <package>/_compile/_slot_worker.py --slot <folder>`). Papers and section previews are compiled there, and only new or changed files come back; no engine starts in the server's own process. Compiles wait in a fair queue, and the editor shows the place in it. No version comparison, archive or arXiv export there. Works with `COMPILE_OFF` set. | unset (compiled in place) | paths |
| `SCITEX_WRITER_COMPILE_AT_ONCE` | How many compiles run together in the slots. The other slots are spare: a slot's container ends after every job, and nobody waits for it. | as many as there are slots | int |
| `SCITEX_WRITER_ENGINE` | Compilation engine of the manuscript: `tectonic`, `latexmk`, `3pass` or `auto`. Supplementary and revision always use `3pass`. For XeLaTeX set `compilation.engines.latexmk.program: xelatex` in `config/config_manuscript.yaml`. | `compilation.engine` in that file, else `auto` | enum |
| `SCITEX_WRITER_DARK_MODE` | Render PDF with dark page + light text (preview only; equivalent to the `-dm`/`--dark-mode` flag and `theme: dark` config). Does NOT adapt figures — they stay light, so use light mode for submission. | `false` | bool |

Draft mode (a single pass) is the `--draft` flag and full engine output the
`--verbose` flag of `compile.sh`; the scripts overwrite `SCITEX_WRITER_DRAFT_MODE`
and `SCITEX_WRITER_VERBOSE_*` from them. The citation style is `citation.style` in
`config/config_<doctype>.yaml`.

## Pre-compile / post-compile checks (severity)

Each check has a severity, `off`, `warn` or `error`; precedence is the CLI flag > the env var below >
project `./config.yaml` > user `~/.scitex/writer/config.yaml` > the per-check
default. Setting `off` disables a check; `warn` reports but exits 0; `error`
exits non-zero.

| Variable | Purpose | Default | Type |
|---|---|---|---|
| `SCITEX_WRITER_LINT_STRICT` | Tighten `check-limits` + `check-overflow` warnings to errors (the legacy strict toggle). Scoped to those two checks only. | `false` | bool |
| `SCITEX_WRITER_LIMITS` | Severity for the word/reference-limit check. `--strict`/`limits.strict` tighten to `error`. | `warn` | enum |
| `SCITEX_WRITER_OVERFLOW` | Severity for the off-page overflow check. `--strict`/`overflow.strict` tighten to `error`. | `warn` | enum |
| `SCITEX_WRITER_PAPER_SYMLINK` | Severity for the `paper -> .scitex/writer` symlink check (`off`/`warn`/`error`/`repair`). Private convention. | `warn` | enum |
| `SCITEX_WRITER_MEDIA_PROVENANCE` | Severity for the media-symlink/provenance check on `caption_and_media/`. Private convention. | `off` | enum |
| `SCITEX_WRITER_REFERENCES` | Severity for the cross-reference/citation/label check. A broken `\ref`/`\cite` is a real defect. | `error` | enum |
| `SCITEX_WRITER_FLOAT_ORDER` | Severity for the figure/table reference-order check. `--level` governs only the gating exit; `--fix`/`--dry-run` always run regardless of level. | `error` | enum |
| `SCITEX_WRITER_CAPTION_FOOTNOTE` | Severity for the `\footnote`-in-`\caption{}` lint. | `error` | enum |
| `SCITEX_WRITER_REF_INTEGRITY` | Severity for the pre-compile reference-integrity gate. Research = `project-type: research`. | `error` (research) / `warn` | enum |
| `SCITEX_WRITER_TABLE_DECIMALS` | Severity for the table decimal-consistency safety-net lint. Reads the COMPILED table `.tex` and warns when a numeric column's cells disagree on decimal places. A table prints its CSV as it is written, so give a column one number of places there. | `warn` | enum |
| `SCITEX_WRITER_NUMBER_LITERALS` | Severity for the typed-number check: numbers in the text that are not cited with `\vclaim`. Kinds of numbers that are no results are listed under `number_literals.allow` in the project `config.yaml`. | `off` | enum |
| `SCITEX_WRITER_CLEW_VERIFY` | Severity for the pre-compile clew provenance gate — re-verifies every clew-registered claim against its bound source. Default `error` for **research** projects (`.scitex/dev/config.yaml` `project-type: research`), `off` otherwise. NO_CLAIMS and a missing `clew` CLI warn (never block) unless `clew_verify.require_claims` is set. `clew_verify.strict` / `--strict` forwards `--strict` to clew; `clew_verify.require_claims` / `--require-claims` makes NO_CLAIMS + missing-clew hard-fail at the resolved level (ADR-0021). | `error` (research) / `off` | enum |
| `SCITEX_WRITER_SIGNATURE_FOOTER` | Last-page "Compiled with SciTeX Writer vX.Y.Z · scitex vA.B.C" line. `0`/`false`/`no`/`off` turn it off. Overrides `signature_footer:` in the project and user `config.yaml`. PDF Creator/Producer metadata is always written. | on | bool |
| `SCITEX_WRITER_PAPER_VERSION` | The paper's version at the foot of every page (`Draft v0.7, 2026-12-26 16:38`). `0`/`false`/`no`/`off`: no line, for the submission. Other text is printed instead of the git tag. Overrides `paper_version:` in the project `config.yaml`. | git tag | text |
| `SCITEX_WRITER_CLEW_BIN` | Path to the `clew` executable used by the provenance gate. | `clew` on `PATH` | path |
| `SCITEX_WRITER_CLEW_PRESENTATION` | Primary ON/OFF switch for the page-1 clew *presentation* layer (marks/badge/explainer/signature/intro), resolved pre-compile by `render_clew_toggles.py`. `on`/`true`/`yes` enables the full co-author-facing set; `off` disables all. Overrides the project `.scitex/writer/config.yaml` `clew_presentation` key (which may instead be a per-toggle mapping — see below). Unset and no config key = off; new projects are created with `clew_presentation: on` in their `config.yaml` (see `19_provenance-marks.md`). | `off` | enum |

> **`clew_presentation` toggle set** (config-mapping keys under
> `.scitex/writer/config.yaml` `clew_presentation:`, each `true`/`false`,
> absent = off). The env primary `SCITEX_WRITER_CLEW_PRESENTATION=on` enables
> the **primary set** (`markers`, `badge`, `explainer`, `signature`, `intro`);
> `legend`, `legend_first` and `attest` are **opt-in only** (never enabled by primary-on).
>
> | key | effect |
> |---|---|
> | `markers` | verdict-colored wavy underlines on `\clewval`/`\clewmark`/`\clewcite`/`\clewfig` |
> | `badge` | "Clew Verified" stamp auto-placed at page-1 top |
> | `intro` | "Provenance marks" box at the top of the document |
> | `legend` | status-color key at end-of-doc (opt-in) |
> | `explainer` | "How to read provenance marks" box (author-placed via `\clewExplainer`) |
> | `signature` | "Compiled by SciTeX Writer." colophon at end-of-doc |
> | `attest` | "Provenance audited by SciTeX Clew" line at end-of-doc (opt-in) |
> | `legend_first` | auto-emit the status-color key at the **top of page 1** (opt-in; independent of `legend`, excluded from the primary set so it never double-renders) |
| `SCITEX_WRITER_COMPILE_ARTIFACTS` | Severity for the POST-compile verification gate. Fails loud when the compiled `.tex` references `\includegraphics` (N>0) but the PDF embeds 0 images (silent figure miss), plus secondary log deficiency signals. PDF embedding check needs poppler (`pdfimages`); skipped-with-warning when absent. | `error` | enum |
| `SCITEX_WRITER_ENGINE_ROOT` | The compile engine (`compile.sh`, `scripts/`, `config/load_config.sh`) to run. Default: the installed package's. Set it only to run a checkout under development; the compile scripts export it to each other. | installed package | path |
| `SCITEX_WRITER_LOG_DIR` | Where the engine writes its per-step logs. Set by every compile entry point to `<workspace>/logs`, so nothing is written into the package. | `<workspace>/logs` | path |

The same levels apply to `SCITEX_WRITER_CLAIM_CITATIONS`, `SCITEX_WRITER_CLAIM_VALUES`
and `SCITEX_WRITER_SENTENCE_CLAIMS` (default `error`), `SCITEX_WRITER_CITATION_TRUST`
(`warn`), `SCITEX_WRITER_CITATIONS` and `SCITEX_WRITER_FIGURE_MEDIA` (`error` for
research projects, else `warn`) and `SCITEX_WRITER_CLEW_COMPLETENESS` (`error` for
research projects, else `off`).

> **`references` vs `ref_integrity` are separate knobs.** `references` is the
> advisory cross-reference/citation/label *report*; `ref_integrity` is the
> *pre-compile integrity gate*. Downgrading `references` (e.g. to `off`) does
> **not** disable `ref_integrity`, so a broken `\ref` can still block a compile
> via the gate — defense in depth by design.

## Branding & naming

| Variable | Purpose | Default | Type |
|---|---|---|---|
| `SCITEX_WRITER_ALIAS` | Import alias shown in docstring examples. | `sw` | string |
| `SCITEX_WRITER_BRAND` | Package name shown in docstrings and the usage guide. | `scitex-writer` | string |

## Guidelines / Asta prompts

| Variable | Purpose | Default | Type |
|---|---|---|---|
| `SCITEX_WRITER_GUIDELINE_ABSTRACT` | Override path for the abstract guideline (Markdown); the other sections likewise, e.g. `SCITEX_WRITER_GUIDELINE_METHODS`. | bundled | path |
| `SCITEX_WRITER_PROMPT_ASTA_COAUTHORS` | Asta coauthors-prompt override path. | bundled | path |
| `SCITEX_WRITER_PROMPT_ASTA_RELATED` | Asta related-work prompt override path. | bundled | path |

## Feature flags

- **opt-in:** `SCITEX_WRITER_DARK_MODE=true`.
- **opt-out:** `SCITEX_WRITER_SIGNATURE_FOOTER=off`, `SCITEX_WRITER_PAPER_VERSION=off`.

## Audit

```bash
grep -rhoE 'SCITEX_[A-Z0-9_]+' $HOME/proj/scitex-writer/src/ | sort -u
```
