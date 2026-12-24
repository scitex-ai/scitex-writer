---
description: |
  [TOPIC] Provenance marks — the "Provenance marks" box, claims badge and coloured underlines scitex-clew supplies to a compiled manuscript.
  [DETAILS] How to turn them on/off (`clew_presentation` in config.yaml), what each colour means, who owns what (Clew: data + wording; Writer: rendering), and what an author does to get them.
tags: [scitex-writer-provenance-marks]
---

# Provenance marks

A manuscript with registered Clew claims compiles with:

- a **"Provenance marks" box** at the top: a short explanation written by
  scitex-clew and a key to the four colours;
- a **badge**: "Clew Verified" when every claim verifies, else
  "N claims, M unverified";
- a **coloured wavy underline** on every `\clewval{id}` value (hover shows the
  status and the source file).

Nothing is shown for a project that has no Clew claims.

## What each mark means

| Colour | Status | Meaning (Clew's wording, as printed in the box) |
|---|---|---|
| green | verified | matches its source; the analysis behind it still checks out |
| amber | suspect | not confirmed: never checked, or its analysis trail is broken |
| red | failed | differs from its source, or the source changed or is gone |
| purple | exception | matches its source, but a hand-declared step is not checked |

The meanings come from Clew (`\clew@meaning@<status>` in `clew_rendered.tex`,
written by Clew 0.46 and later): the same text the Live Paper Key shows, so
the PDF and the web reader say the same thing. With an older Clew the box
lists the four labels without meanings and the compile warns.

The box ends with one small grey line saying what provided the marks
("Provenance marks provided by SciTeX Clew vX.Y.Z", linked to Clew's project
page). Clew writes it (`\clewAttributionText` / `\clewAttributionURL`, Clew
0.47 and later); with an older Clew the line is simply absent.
From Clew 0.49 the line starts with Clew's icon (`\clewAttributionIcon`, a
vector PDF Clew places in `00_shared/`), and the "Compiled with SciTeX Writer"
footer starts with Writer's icon (shipped in the package, copied to
`00_shared/` with the version stamp). No network or conversion at compile time.

A mark records **provenance** — where a value came from and that it is
unchanged since. It does not say the analysis is correct.

## Use it (author)

1. Register the numbers you report as Clew claims from your analysis
   (`stx.io.save` inside `@stx.session` records the lineage;
   `clew claim add ...` / `scitex_clew.add_claim(...)` binds a value to its
   source file).
2. Write `\clewval{<claim_id>}` in the manuscript where the value appears.
   It records its position like `\vclaim`, so a Live Paper reader boxes it
   (`<pdf>-anchors.json`).
3. Compile as usual (`scitex-writer compile manuscript`). The pipeline runs
   `clew export-tex`, which re-verifies every claim and writes
   `00_shared/clew_rendered.tex`; Writer renders it.

## Turn it on or off

The workspace `config.yaml` key `clew_presentation`:

```yaml
clew_presentation: on        # box + badge + underlines (new projects)
clew_presentation: off       # hide everything
clew_presentation:           # pick parts
  markers: true              # coloured underlines
  badge: true                # "N claims, M unverified"
  intro: true                # the "Provenance marks" box
  signature: false           # "Compiled by SciTeX Writer" footer
```

The box, the badge and the closing line are printed only when the text marks
something (`\vclaim`, `\sclaim`, `\clewval` and the like). A claim that is only
registered prints no box. The badge counts the claims printed in this document.
A printed claim that Clew does not know, or whose id cannot be read from the
source, counts as not verified.

Projects created by `scitex-writer create-project` start with
`clew_presentation: on`. Existing projects keep their setting (absent = off).
`SCITEX_WRITER_CLEW_PRESENTATION=on|off` or `compile --clew-overlay` overrides
the config for one run. The config is also read from
`<git root>/.scitex/writer/config.yaml` (a writer nested in a larger repo).

## Who owns what

| | Owner |
|---|---|
| which claims, values, statuses, colours, counts, the explanation and the status wording | scitex-clew (`clew export-tex` → `00_shared/clew_rendered.tex`) |
| layout: box, badge, underlines (no link border), tooltips | scitex-writer (`00_shared/latex_styles/clew_presentation.tex`) |

With a scitex-clew older than 0.44 (no `export-tex`), Writer renders the data
from `.scitex/clew/runtime/claims.json` itself and the box shows
"Provenance wording pending" until scitex-clew is upgraded.

## Troubleshooting

- **All claims unverified / no lineage** — the analyses ran against a
  different Clew store than the claims, or a store is missing. Set
  `SCITEX_STORE_DSN` identically in every process; on a managed database run
  `clew store provision --dsn <migration-identity DSN>` once.
- **`clew export-tex failed` warning** — the compile continues with the
  previous marks; the lines under the warning are Clew's own error.
