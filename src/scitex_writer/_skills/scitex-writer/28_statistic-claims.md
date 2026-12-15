---
description: |
  [TOPIC] Statistic claims
  [DETAILS] A statistic claim (test statistic, p-value, effect size) typeset from its fields (t/chi2/F/r with d, eta2 or odds_ratio) or, for any other test or effect size (Brunner-Munzel, Mann-Whitney, Cliff's delta, ...), from a template that sees the fields plus p_fmt; every field located in its source and re-checked.
tags: [scitex-writer-statistic-claims]
---

# Statistic claims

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

- Locate every printed field (`source_keys`), so the pre-compile check and
  `clew verify` re-read each one; a template string is never compared.
- `p_fmt` prints `< 0.001` below the display floor, else `= 0.042`
  (`= .042` in APA style).
- A template naming a field the claim lacks falls back to the field
  rendering.
