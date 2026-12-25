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

| Part | Default | Meaning |
|---|---|---|
| Main text (introduction to discussion) | 3,500 words | an upper limit, not a goal |
| Abstract | 300 words | an upper limit, not a goal |
| Supplement | no number | only what a reviewer needs to check the paper; nothing said twice |

The venue's own limit wins when it is stricter. When the venue allows more, keep the
house default unless the author decides otherwise.

## Per project

A new paper starts with these two numbers in `config/config_manuscript.yaml`, and being over
them is a warning. A paper made before this default keeps its own file: look there first, `~`
means "not checked". Change it like this:

```yaml
limits:
  strict: true        # over a limit stops the build; false (the default) only warns
  references: ~       # e.g. 50
  words:
    abstract:  300
    main_text: 3500   # introduction + methods + results + discussion
```

`<name>: 200` limits any other file `contents/<name>.tex`; `main_text` stays the sum of the four.

## A Japanese text is counted in characters (文字数)

Every printed character counts as one, punctuation, Latin letters and digits included; white
space and line breaks do not count.

```yaml
limits:
  unit: auto          # auto | characters | words
  characters:
    abstract:  400
    main_text: 8000
```

- `auto` counts characters when the text holds kana and most of its letters are kana or kanji,
  and words otherwise. `limits.words` is then not applied, and the check says so.
- A heading, a footnote, a caption, the text of an `\input` and what your own macro prints count
  with their characters; `\vclaim` counts as its value.
- In a formula each letter, digit and sign counts as one, `\sin` as three. `\ref` counts as one.
- `\cite`, labels, comments, picture files and the cells of a table count as nothing.
- The first page then says 「図 1 点、表 0 点、要旨 312 文字、本文 4,210 文字（…）」. It prints this line
  with XeLaTeX, which the writer uses for such a text; under pdfLaTeX it is the English line with
  "characters". A `contents/wordcount.tex` you changed yourself keeps your wording.

Write the source of each number as a comment (venue and year, or who decided and when).

## Check

- `scitex-writer compile` counts the text anew before it starts and compares them.
- `scitex-writer check-limits` does the same without a compile.
- The shell way (`compile.sh`) does not check the limits; run `check-limits` beside it.

## Supplement and revision

- **Supplement:** no limit is set, and nothing is checked unless you add a `limits:` block to
  `config/config_supplementary.yaml`. The rule is the reader's time: keep
  what a reviewer needs to check a statement of the paper, and say it once.
- **Revision:** the revised paper is still the manuscript, so its limits stay in force; what a
  reviewer asked to add must fit in, or go to the supplement. The letter of response has no
  limit. Write in it what changed and where, not the whole passage again.

## Over the limit

1. Delete what is said twice, then what no claim depends on.
2. Move details a reviewer may want to look up to the supplement, and point to them once.
3. Never raise the limit in the config to get the build through; that is the author's decision.
