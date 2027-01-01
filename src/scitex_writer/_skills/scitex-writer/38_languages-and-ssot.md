---
description: |
  [TOPIC] Keep the original (SSOT) of a paper in several languages
  [DETAILS] Carry what people wrote in a language into the original, and from there into the other languages.
tags: [scitex-writer-languages-and-ssot]
---

# Keep the original of a paper in several languages

A paper whose `config.yaml` says `languages: {original: en, others: [ja], master: ai}`
has one original, the SSOT. People write in the languages (`languages/ja/`, and
`languages/en-x-author/` for English); the page refuses their edits of the
original. You, the agent, bring them together.

## One round

1. List what waits: `scitex-writer languages list-changes PAPER --quiet-for 120
   --json` (texts somebody is still writing are left out), or the
   tool `writer_languages_list_changes`. Nothing in `waiting`: you are done.
2. For each entry look at `side`:

   | side | what happened | what you do |
   |---|---|---|
   | `language` | a person changed the language | write the change of meaning into the original |
   | `original` | the original went on | write its change into the language |
   | `both` | both changed | join them where they do not disagree; else ask the authors, mark nothing |
   | `unknown` | never compared | compare the whole texts, treat each difference as above |

   `in_language` and `in_original` hold the changed paragraphs, before and after.
3. Change only the paragraphs that carry the change. Do not polish the others.
4. Mark it: `languages mark-in-step PAPER LANGUAGE PATH --version V
   --original-version W`. V and W are those of the texts you compared, after
   your own edit: list again to get them. `file_changed` means that somebody
   wrote meanwhile: begin again at 1 for this entry. Between your edit and the
   mark the list says `both`, because your own change counts too.
5. List again. A change of the original makes the other languages wait with
   side `original`; go on until nothing waits but what you asked about.

## Never

- Change a number, a unit, a `\cite`, a `\ref`, a formula or a claim id while you
  carry a sentence over. If a person changed a number in a language, carry that
  number, and name it in your report: its source has to be checked.
- Choose between two authors who disagree. Say what each wrote and ask.
- Mark an entry you did not compare.
- Fill a section that an author emptied, or empty one, without a word.

## Report

One line for each entry: language, file, what changed in meaning. Then what you
asked and what still waits.
