---
description: |
  [TOPIC] Highlights and highlighted claim spans
  [DETAILS] Journal Highlights read on their own: past tense, one finding per bullet with its number, unit and comparison; nothing a cold reader cannot resolve (undefined abbreviations, internal labels such as E1/H2 or configuration names, private method nicknames), while proper nouns and established names stay; ~85-character cap; the same rule for the span a \vclaim / \sclaim highlights in the Live Paper; bad -> good pairs.
tags: [scitex-writer-writing-highlights]
---

# Highlights (Elsevier-Style Bulleted List)

Journal highlights (a short bulleted list, typically 3–5 bullets) MUST be:

- **Past tense** — report what was done/found, not a present-tense capability: "A GPU-accelerated phase-amplitude coupling implementation was developed" (not "GPU PAC makes analysis tractable").
- **Read on their own** — a reader who sees ONLY the Highlights must understand every bullet. Each bullet is one finding: subject, what was found, and the key number with its unit and comparison ("vs. baseline", "vs. manual review"). Name the cohort/disease ("in patients with epilepsy").
- **Nothing a cold reader cannot resolve** — no undefined abbreviations, no internal labels (experiment/hypothesis ids such as E1, H2; configuration or arm names), no private method nicknames. Spell them out or drop them; the Highlights are a separate document, like the abstract.
- **Proper nouns stay** — named datasets, tools and established terms (a public dataset's name, "Catch-22") are fine. Do not flatten every bullet into bland generic prose; remove only what the reader cannot resolve.
- **Real numbers only**, no unsupported claims.
- **Within the character cap** — Elsevier ≈ 85 characters per bullet.

| DO NOT | DO |
|--------|-----|
| "GPU PAC makes multi-year analysis tractable" (present, tool-y) | "A GPU-accelerated phase-amplitude coupling implementation was developed" (past) |
| "Pathological channels are focal and stable" (present) | "Pathological channels were spatially focal and stable for months" (past, standalone) |
| "E2: SOZ-Net hit 0.87 AUC" (label, private nickname, no comparison) | "On CHB-MIT, seizure onsets were located at 0.87 AUC vs. 0.71 for visual review" (named dataset kept) |

## Highlighted claim spans read on their own too

The same rule applies to the text a claim highlights in the Live Paper (`\vclaim`, `\sclaim`): readers see the span alone in the popup or highlight, so it must make sense out of context — no undefined abbreviations, internal labels or "this/it" pointing outside the span.

| DO NOT | DO |
|--------|-----|
| `\sclaim{s}{auc}{It held for all H1 patients.}` | `\sclaim{s}{auc}{Detection sensitivity stayed above 0.90 in all 40 patients.}` |

## Related

- [24_writing-proofreading-style.md](24_writing-proofreading-style.md) — terminology spelling-out rule, tone, anti-patterns
- [27_sentence-claims.md](27_sentence-claims.md) — `\sclaim`
- [30_writing-abstract.md](30_writing-abstract.md) — abstract (also self-contained)
