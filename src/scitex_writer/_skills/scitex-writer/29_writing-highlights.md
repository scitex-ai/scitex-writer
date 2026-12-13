---
description: |
  [TOPIC] Highlights and highlighted claim spans
  [DETAILS] Journal Highlights read on their own: past tense, one plain finding per bullet (subject, result, number with unit and comparison), no undefined abbreviations, internal labels (E1, H2), configuration names or method nicknames, ~85-character cap; the same standalone rule for the span a \vclaim / \sclaim highlights in the Live Paper; bad -> good pairs.
tags: [scitex-writer-writing-highlights]
---

# Highlights (Elsevier-Style Bulleted List)

Journal highlights (a short bulleted list, typically 3–5 bullets) MUST be:

- **Past tense** — report what was done/found, not a present-tense capability: "A GPU-accelerated phase-amplitude coupling implementation was developed" (not "GPU PAC makes analysis tractable").
- **Read on their own** — a reader who sees ONLY the Highlights must understand every bullet. Each bullet is one plain finding: subject, what was found, and the key number with its unit and comparison ("vs. baseline", "vs. manual review"). Name the cohort/disease ("in patients with epilepsy").
- **No undefined abbreviations, internal labels or jargon** — no experiment/hypothesis ids (E1, H2), configuration or arm names, method nicknames. Spell the term out or drop it; the Highlights are a separate document, like the abstract.
- **Real numbers only**, no unsupported claims.
- **Within the character cap** — Elsevier ≈ 85 characters per bullet.

| DO NOT | DO |
|--------|-----|
| "GPU PAC makes multi-year analysis tractable" (present, tool-y) | "A GPU-accelerated phase-amplitude coupling implementation was developed" (past) |
| "Pathological channels are focal and stable" (present) | "Pathological channels were spatially focal and stable for months" (past, standalone) |
| "E2: SOZ-Net hit 0.87 AUC" (label, nickname, abbreviation, no comparison) | "Seizure-onset zones were located at 0.87 AUC vs. 0.71 for visual review" |

## Highlighted claim spans read on their own too

The same rule applies to the text a claim highlights in the Live Paper (`\vclaim`, `\sclaim`): readers see the span alone in the popup or highlight, so it must make sense out of context — no undefined abbreviations, internal labels or "this/it" pointing outside the span.

| DO NOT | DO |
|--------|-----|
| `\sclaim{s}{auc}{It held for all H1 patients.}` | `\sclaim{s}{auc}{Detection sensitivity stayed above 0.90 in all 40 patients.}` |

## Related

- [24_writing-proofreading-style.md](24_writing-proofreading-style.md) — terminology spelling-out rule, tone, anti-patterns
- [27_sentence-claims.md](27_sentence-claims.md) — `\sclaim`
- [30_writing-abstract.md](30_writing-abstract.md) — abstract (also self-contained)
