---
description: |
  [TOPIC] Length limits
  [DETAILS] How long a paper may be: house defaults (main text 3,500 words, abstract 300, supplement no limit but only what is needed) and the per-project `limits:` block that makes the build check them.
  Read BEFORE writing or extending any manuscript text, and whenever a venue or its limits change.
  Set `limits:` in `config/config_manuscript.yaml` with `strict: true`, then compile or run `scitex-writer check-limits`.
tags: [scitex-writer-length-limits]
---

# Length limits: set them before you write

A reviewer reads every word. Set the limits first, write inside them.

| Part | House default | Meaning |
|---|---|---|
| Main text (introduction to discussion) | 3,500 words | an upper limit, not a goal |
| Abstract | 300 words | an upper limit, not a goal |
| Supplement | no number | only what a reviewer needs to check the paper; nothing said twice |

The venue's own limit wins when it is stricter. When the venue allows more, keep the
house default unless the author decides otherwise.

## Per project

`config/config_manuscript.yaml` of the paper (the template ships every limit as `~`, that is
"not checked"):

```yaml
limits:
  strict: true        # over a limit stops the build; false only warns
  references: ~       # e.g. 50
  words:
    abstract:  300
    main_text: 3500   # introduction + methods + results + discussion
```

Write the source of each number as a comment (venue and year, or who decided and when).

## Check

- Every compile checks the limits from the word counts it just made.
- `scitex-writer check-limits` checks without a new compile.

## Over the limit

1. Delete what is said twice, then what no claim depends on.
2. Move details a reviewer may want to look up to the supplement, and point to them once.
3. Never raise the limit in the config to get the build through; that is the author's decision.
