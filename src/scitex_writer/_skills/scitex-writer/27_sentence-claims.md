---
description: |
  [TOPIC] Sentence claims
  [DETAILS] \sclaim{id}{supports}{sentence}: a sentence registered as a claim verified through the value/statistic/figure/table claims, citations (cite:<key>) and files (file:<path>) it rests on; automatic supports from \vclaim and \cite inside; SUPPORT_FAILED in the marks; lint for an empty supports list.
tags: [scitex-writer-sentence-claims]
---

# Sentence claims: `\sclaim` (what a sentence rests on)

A conclusion sentence is an inference resting on evidence: value, statistic,
figure and table claims, citations, or code/config for a methods sentence.
Register it with what it rests on; Clew checks the chain of evidence, not the
inference.

```latex
\sclaim{robust}{fig_acc}{Hence an accuracy of \vclaim{acc} over
  \vclaim{n_runs} runs is robust \cite{Smith2020}.}
\sclaim{lr}{file:config/train.yaml}{We trained with a learning rate of 0.01.}
```

- Prints the sentence unchanged. Arguments: id, supports (comma-separated:
  claim ids, `cite:<key>`, `file:<path>`), sentence.
- Supports = the listed entries + every `\vclaim{x}` / `\clewval{x}` and every
  `\cite{k}` (`\citep`, `\citet`, ...; as `cite:k`) inside the sentence,
  de-duplicated. Above: `fig_acc, acc, n_runs, cite:Smith2020`.
- Before every compile (`run_provenance_checks.sh`):
  `check_sentence_claims.py` fails an `\sclaim` that rests on nothing (level
  `sentence_claims`, default `error`), and `register_sentence_claims.py`
  registers each one as a `sentence` claim (Clew `text`) located at its call,
  registers a citation claim for a cited key that has none, and withdraws
  the sentence claims whose `\sclaim` was removed.
- When a support fails, the sentence fails too (`SUPPORT_FAILED`). With the
  provenance marks on it is underlined in that colour, and its tooltip names
  the failing upstream (`SUPPORT_FAILED: robust -> acc (HASH_MISMATCH)`,
  from `00_shared/sclaims_rendered.tex`).
- When every support verifies, the mark is a neutral grey, not green: Clew
  checks the evidence; what the sentence concludes is up to the authors.
- The sentence must read on its own (the Live Paper shows the span alone):
  no undefined abbreviations, internal labels (E1, H2) or "this/it" pointing
  outside it. See [29_writing-highlights.md](29_writing-highlights.md).
- Never a support: another sentence (Clew refuses it, and cycles).
- Definitions, hypotheses and speculation are plain prose: no `\sclaim`.
  `\noclaim` stays only for result-looking numbers that are not results.
- Python / MCP / CLI: `sw.claim.add(..., "sentence", {"text": ...},
  supports=[...])`, `writer_claim_add(..., supports=[...])`,
  `scitex-writer claims add <id> sentence '{"text": "..."}' --supports a,cite:k`.
  Entries go to `scitex_clew.add_claim(supports=...)` unchanged.
