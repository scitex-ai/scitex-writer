---
description: |
  [TOPIC] Claims
  [DETAILS] Verifiable claims — registered in the scitex-clew store (one claim store), rendered as \vclaim, value-checked against their source before every compile; \sclaim sentences verified through the claims, citations and files they rest on.
tags: [scitex-writer-claims]
---

# Claims

Claims are verifiable statements linked to evidence (data, figures, statistics).
Every claim is registered with **scitex-clew** — the single claim store — so a
`\vclaim{id}` back-traces through clew's DAG to the recorded
input -> executable -> output that produced it.

## Storage (one store, no fallback)

- `writer_claim_add` / `sw.claim.add` call `scitex_clew.add_claim(claim_id=<id>,
  file_path=<tex with the \vclaim call site>, line_number,
  claim_value=<rendered display string>, source_file=<output_file>,
  source_session=<session_id>, value=<the located fields>, source_keys,
  tolerance, metadata={"schema": "scitex-writer-claim/2", type, value,
  context, test}, project_root=<project>)` — clew's native columns, so
  `clew verify` (and live-paper's clew evidence provider) re-reads every
  located value itself. Rows written by writer < 2.44 (all fields packed in
  `claim_value` as `scitex-writer-claim/1` JSON) are still read.
- Every clew call is scoped by `project_root`; the working directory is never
  changed, so one process can serve many projects.
- A claim without `source_keys` is allowed: clew shows it as "registered, not
  checkable" (it tries to find the stated number in the source; ambiguous or
  absent -> unchecked, never passed).
- `00_shared/claims.json` is a **derived export** of the store
  (`"_derived_from": "scitex-clew"`), regenerated after every change. Do not
  edit it; edits are overwritten (the store wins, with a warning).
- A **legacy** writer-owned `claims.json` is migrated into clew on first read,
  loudly (WARN log + `notices`); the original is kept as
  `00_shared/claims.json.pre-clew`.
- No scitex-clew, or store unreachable (`SCITEX_STORE_DSN`): every claim call
  returns `success: False, error_kind: "clew_unavailable"`, and the compile's
  Claims Render step aborts. There is **no** local-JSON fallback.
- Remove = clew `supersede_claim` (audit trail kept; re-adding the same id
  makes it active again).
- `output_hash`, if given, must match the file's current SHA-256, else the
  claim is refused (the value came from another version of the file).

## Value-vs-source check

A hash proves the source file is unchanged; it cannot prove the manuscript
number was copied from it correctly. Record WHERE each value lives:

```python
sw.claim.add(
    "./paper", "auc", "value", {"value": 0.91},
    output_file="results/metrics.json",
    source_keys={"value": {"pointer": "/test/auc"}},       # json/yaml: RFC 6901
)
sw.claim.add(
    "./paper", "s02_acc", "value", {"value": 0.83},
    output_file="results/per_subject.csv",
    source_keys={"value": {"row": {"subject": "S02"}, "column": "acc"}},  # csv/tsv
    tolerance={"abs_tol": 0.005},                           # optional
)
```

- Keys of `source_keys` are fields of the claim `value` dict (`"."` = a bare
  scalar value). A string locator is shorthand for `{"pointer": ...}`.
  `row` is a 0-based int or a `{column: value}` selector matching exactly one row.
- Tolerance: per-locator `abs_tol`/`rel_tol` > claim-level `tolerance` >
  implied by the written precision (`0.91` -> ±0.005). Strings compare exactly.
- A claim that already disagrees with its source is refused at registration.
- Before every compile, `scripts/python/check_claim_values.py` (in
  `run_provenance_checks.sh`) re-reads every located value and fails on a
  mismatch. Level `claim_values` (`--level`, `SCITEX_WRITER_CLAIM_VALUES`,
  `config.yaml`), default `error`. Claims without `source_keys` are listed as
  unchecked, never as passed.

## Statistic claims

`{"t", "df", "p", "d"}`, `{"chi2", "df", "p"}`, `{"F", "df1", "df2", "p", "eta2"}`
and `{"r", "p"}` are typeset from their fields. Any other test or effect size
takes a `template` (or `template_<style>`), which sees the fields plus `p_fmt`
(the p-value as the style prints it):

```python
sw.claim.add("./paper", "latency_bm", "statistic",
    {"W": 6.98, "p": 5.2e-11, "delta": 0.457,
     "template": "$W = {W:.2f}$, $p {p_fmt}$, Cliff's $\\delta = {delta:.2f}$"},
    output_file="results/stats.csv",
    source_keys={"W": {"row": 0, "column": "statistic"},
                 "p": {"row": 0, "column": "pvalue"},
                 "delta": {"row": 0, "column": "cliffs_delta"}})
```

## Sentence claims

A sentence resting on evidence: `\sclaim{id}{supports}{text}`, see
[27_sentence-claims.md](27_sentence-claims.md).

## Claim positions in the PDF

Every compile writes `<pdf stem>.pdf-anchors.json` beside the PDF (e.g.
`01_manuscript/manuscript.pdf-anchors.json`), the file a Live Paper reader uses
to box each claim:

```json
{"schema": "scitex-writer.pdf-anchors/v1", "pdf": "manuscript.pdf",
 "pdf_sha256": "<sha256 of the PDF bytes>",
 "anchors": {"acc_mean": {"page": 3, "bbox": [x0, y0, x1, y1],
                          "rects": [{"page": 3, "bbox": [...]}],
                          "occurrences": [{"page": 3, "bbox": [...]}]}}}
```

- `page` is 1-based; boxes are PDF points from the bottom-left page corner.
- `rects` has one box per line of a claim that wraps (also across a page or
  column break); `bbox` is their union on the page where the claim starts.
- A claim printed more than once is anchored at its first place in reading
  order; `occurrences` lists them all.
- `\vclaim` records the positions in the `.aux`
  (`scripts/python/emit_claim_anchors.py` reads them). Copy the file with the
  PDF; a reader ignores it when `pdf_sha256` does not match the PDF.
- Figures are in the same file: `figures[<figure id>] = {"page", "bbox",
  "image", "source_image", "recipe", "label", "figrecipe"}`, keyed by the `id`
  figrecipe records beside each saved figure (else the image file stem), and
  the same box in `anchors[<figure id>]` with `"kind": "figure"`.
- For a figure saved inside a Clew session, by figrecipe or any other way
  (`stx.io.save` of a composed image; the media file may be a link to the
  script's output), the compile registers a Clew figure claim
  (`register_figure_claims.py`), kept only when Clew knows the run that
  produced the image. Its id is the figure's LaTeX label (else the source
  image's project-relative path), which survives a redraw; figrecipe's id
  does not. The id is written back as `figures[<figure id>].claim_id` and the
  box copied to `anchors[<claim id>]`, so a Live Paper reader marks the
  figure and opens its evidence. Each compile withdraws the figure claims it
  registered earlier for that document that are no longer current; an id that
  already names someone else's claim is left alone.
- In the PDF (Clew markers on), a figure claim is a thin vertical bar in its
  status colour, 1.5 mm left of the text column and as tall as the graphic;
  no frame. The figure carries the claim's tooltip. `bar_x` in the anchors
  file says where the bar is, so a reader draws its own bar on it. Override
  in the preamble: `\newdimen\clewfigbarsep \clewfigbarsep=6mm` (into the
  line-number column), `\newdimen\clewfigbarwidth \clewfigbarwidth=1pt`.

## Marking numbers that are not results: `\noclaim{}`

A Live Paper coverage check flags numbers in the running text that no claim
covers. Some numbers are not results and no rule can tell them apart: level
or step names ("level 0, 1 or 2"), a postcode, a statistic quoted from the
literature. **Mark non-result numbers with `\noclaim{}`; Clew won't flag them.**

```latex
The pruned graph has levels \noclaim{0, 1 or 2}.
Earlier work reported \noclaim{73\%} agreement \cite{smith2020}.

\begin{noclaimblock}   % whole paragraphs
...
\end{noclaimblock}
```

- No visual change: the text prints exactly as without the macro. It works
  in captions and section titles too.
- Only for text that is *not* a result. A result belongs in a `\vclaim`.
- The writer marks its own non-result text: every count the word-count line
  prints (`\readwordcount`, the table total), the `wordcount` environment,
  and the elsarticle author/affiliation block.
- The positions go to the anchors file as `"noclaim": [{"page", "bbox"}, ...]`
  (one box per line or block, PDF points from the bottom-left corner);
  scitex-live-paper's coverage check skips anything inside them. Defined in
  `00_shared/latex_styles/noclaim.tex` (loaded by `formatting.tex`).

## Citation verdicts in the PDF

Every compile also writes `<pdf>-citation-verification.json` (e.g.
`01_manuscript/manuscript.pdf-citation-verification.json`): scitex-scholar's
verdict for each cited key, in scitex-live-paper's `citation-verification/v1`
contract (`status` verified / unverified / stub / unknown, `match` doi /
identifier / metadata / unresolved / not_found / placeholder / not_in_bib /
unchecked, plus `doi`, `link`, `reason`). When no check can run (scholar not
installed, no bibliography, `citation_trust.level: off`, offline), the file
says `"checker": {"state": "unchecked", "reason": ...}` and every citation is
`unknown`. scitex-clew's `export_live_paper_bundle` copies both files into the
bundle.

## Many claims at once

Registering a manuscript's claims one `sw.claim.add` call at a time repeats
the store sync, the manuscript scan and both exports for every claim. Pass
the whole list instead:

```python
sw.claim.add_many("./my-paper", [
    {"claim_id": "n_subjects", "claim_type": "value", "value": {"value": 36}},
    {"claim_id": "auc", "claim_type": "value", "value": {"value": 0.91},
     "output_file": "results/metrics.json",
     "source_keys": {"value": {"pointer": "/test/auc"}}},
])
# -> {"success": True, "registered": ["n_subjects", "auc"], "failed": [], ...}
```

A refused claim (e.g. a value that disagrees with its source) is listed in
`failed` and the rest are still registered. Progress (count, rate, ETA) is
logged at INFO every 100 claims.

## MCP Tools

| Tool | Description |
|------|-------------|
| `writer_claim_add` | Register a claim in the clew store (`source_keys`, `tolerance`, `tex_file`, `line_number`, `supports` optional) |
| `writer_claim_add_many` | Register many claims at once (list of `writer_claim_add` arguments); one store sync, one manuscript scan, one export |
| `writer_claim_get` | Get claim by ID |
| `writer_claim_list` | List all claims (with clew status + provenance pointers) |
| `writer_claim_remove` | Retire a claim (clew supersede) |
| `writer_claim_render` | Render claims to LaTeX (`claims_rendered.tex`) from the store |
| `writer_claim_format` | Format claim for display |
| `writer_claim_check_values` | Re-read located values from their sources and compare |
