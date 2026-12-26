---
description: |
  [TOPIC] Compilation
  [DETAILS] Compile manuscript, supplementary, and revision documents to PDF..
tags: [scitex-writer-compilation]
---

# Compilation

## CLI

```bash
scitex-writer compile manuscript     # Main manuscript
scitex-writer compile supplementary  # Supplementary materials
scitex-writer compile revision       # Revision with tracked changes
scitex-writer compile manuscript --language ja  # The translation in languages/ja/
SCITEX_WRITER_DARK_MODE=true scitex-writer compile manuscript  # Dark page, light text
make manuscript                      # Same, via the project Makefile (also -watch, -draft)
```

`--language ja` builds the paper with `languages/ja/` laid over it, in a
temporary copy: a text without a translation is the original's, and the PDF
appears as `01_manuscript/manuscript.ja.pdf` (supplement:
`02_supplementary/supplementary.ja.pdf`) beside the original's. The language must
be named in `config.yaml` (`languages: {original: en, others: [ja]}`). Build the
supplement first, so that the main text finds its section and figure numbers.
There is no comparison PDF for a translation.

The compile engine (`compile.sh`, `scripts/`) is part of the installed
package, not the project: `pip install -U scitex-writer` upgrades it, and a
project created before 2.49 can drop its old copies of the engine with
`scitex-writer update-project --yes` (compiles ignore those engine copies
either way).

The style files in `00_shared/latex_styles/` are different: they are the
project's, copied from the template when the project was created, and a pip
upgrade does NOT refresh them. Compiles use the project's copies, so an
author can adapt fonts, columns or the bibliography style. The exceptions are
the writer-managed files whose macros print claim values and provenance marks
(`clew_presentation.tex`, `noclaim.tex`, `sclaim.tex`): when a project copy
differs from the installed writer's, the compile uses the installed version
and warns, naming the file and `scitex-writer update-project --yes` (add
`--force` if it refuses because of uncommitted changes). An outdated copy
compiled as written could print wrong values without any error. Run
`update-project` after upgrading to refresh every style file. To call
the engine's `compile.sh` directly (for `builds`, `show` or `--watch`), point
it at the project:

```bash
ENGINE=$(python -c "from scitex_writer.workspace_layout import engine_root; print(engine_root())")
SCITEX_WRITER_PROJECT_ROOT=$PWD bash "$ENGINE/compile.sh" manuscript --watch
```

## XeLaTeX for manuscripts

For a manuscript that uses `fontspec`, set the engine and its program in the
project's `config/config_manuscript.yaml`.

```yaml
compilation:
  engine: latexmk
  engines:
    latexmk:
      program: xelatex
```

Install `latexmk`, XeLaTeX and the fonts named in the manuscript on the
compilation host or in its TeX container. The same configuration is read by
the Writer editor and the manuscript compiler. The latexmk backend defaults
to `pdflatex` and runs either program with shell escape disabled.

## Dark mode

Three ways, highest precedence first: the engine's `-dm` / `--dark-mode` flag
> the `SCITEX_WRITER_DARK_MODE=true` env var > `theme: dark` in
`config/config_<doctype>.yaml` (else light). It recolors the **page and text**
of the PDF (style: `00_shared/latex_styles/dark_mode.tex`).

Caveat: dark mode does **not** adapt figures — figure media are raster images
with their own (usually white) backgrounds, so they render as light boxes on a
dark page. Submission builds should use light mode (the default).

## Python API

```python
import scitex_writer as sw

writer = sw.Writer("./my-paper/.scitex/writer")

# Main manuscript
result = writer.compile_manuscript()

# Supplementary materials
result = writer.compile_supplementary()

# Revision with tracked changes
result = writer.compile_revision()

# Get section content
content = writer.get_section("introduction")
content = writer.get_section("methods", doc_type="supplementary")

# Get PDF path
pdf = writer.get_pdf("manuscript")
```

## Clean Compile After Bibliography Changes

After adding/removing BibTeX entries, a clean compile is required:

```bash
# 1. Merge bibliography sources
python3 "$ENGINE/scripts/python/merge_bibliographies.py" 00_shared/bib_files -o bibliography.bib --force

# 2. Clean auxiliary files (required for BibTeX to re-resolve)
rm -f 01_manuscript/logs/manuscript.{aux,bbl,blg}

# 3. Compile
scitex-writer compile manuscript

# 4. Verify
grep "Citation.*undefined" 01_manuscript/logs/manuscript.log | wc -l  # should be 0
```

If undefined citations persist after one compile, the BibTeX pass ordering may need a second clean compile.

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `SCITEX_WRITER_DARK_MODE` | `false` | Dark mode: black background, white text |

A fast single-pass build is `scitex-writer compile-manuscript --draft`; full
pdflatex and BibTeX output is `--verbose` of the engine's `compile.sh`. The
scripts set `SCITEX_WRITER_DRAFT_MODE` and `SCITEX_WRITER_VERBOSE_*` from these
flags, so exporting them has no effect.

## Updating Downstream Projects

Sync a downstream project with the latest scitex-writer template:

```bash
scitex-writer update-project                    # preview, current directory
scitex-writer update-project ~/proj/my-paper    # preview, another project
scitex-writer update-project --yes              # apply (makes a backup first)
scitex-writer update-project --tag vX.Y.Z       # preview against one version
```

## SyncTeX Support

Compilation uses `-synctex=1` to generate `.synctex.gz` files alongside the PDF, enabling editor-PDF synchronization (forward lookup from `.tex` line to PDF position).

## Version stamp (which version made this PDF?)

Every compile rewrites `00_shared/scitex_writer_version.tex` from the
installed package, so the PDF records what built it:

- PDF `/Creator` = `SciTeX Writer vX.Y.Z (scitex vA.B.C)`, `/Producer` =
  `SciTeX Writer vX.Y.Z`. Always written. The scitex part is left out when the
  `scitex` umbrella package is not installed. Read it with `pdfinfo`.
- A small grey line on the **last page only**: `Compiled with SciTeX Writer vX.Y.Z · scitex vA.B.C`. It moves
  nothing, is drawn from the second pass on, and is **on by default**. Off: `signature_footer: false` in the project
  `config.yaml` (next to `00_shared/`) or `~/.scitex/writer/config.yaml`, or `SCITEX_WRITER_SIGNATURE_FOOTER=0`.
- The **version of the paper** at the foot of **every page**: `Draft v0.7, 2026-12-26 16:38`, from the git tag
  (`paper-v0.7`, `manuscript-v0.7` or `v0.7`; `v0.7+3` is three commits later); without a tag date and time
  alone. **On by default.** For the submission: `paper_version: false` in the project `config.yaml`, or
  `SCITEX_WRITER_PAPER_VERSION=off`; other text (quoted: `"0.10"`) is printed instead of the tag.

The compile output includes the word counts per section (a Japanese text: characters).

## Common Issues

**Figures still appearing after removal**: The compile script auto-discovers `.tex` files from `caption_and_media/`. Move ALL files (`.tex`, `.jpg`, `.png`, `.mmd`) to `legacy/`, including those in `jpg_for_compilation/` and `mermaid_originals/` subdirectories. See [12_figures-and-tables.md](12_figures-and-tables.md).

**Tables regenerating after removal**: Same issue — move source `.tex` and `.csv` files from `caption_and_media/` to `legacy/`.

**Dark mode when env says false**: Check that `SCITEX_WRITER_DARK_MODE=false` is exported in the shell environment, not just set in a config file.

**Compile aborts: "yq is present but does NOT run"**: config is read with `yq`;
a broken `yq` (commonly a project `.venv/bin/yq` whose Python shebang no longer
resolves → "bad interpreter") would otherwise yield empty paths and a cryptic
`mkdir ''`/`tee ''` failure. The dependency check now probes `yq` for real and
`load_config.sh` fails loud first. Fix: repair/recreate the venv, or put a
working `yq` (Go build: https://github.com/mikefarah/yq) first on `PATH`.

**Compile reports "did NOT produce a fresh PDF"**: the 3-pass engine records the
output PDF's mtime and fails loud if no *newer* PDF was written — so a stale
pre-existing PDF is never passed off as a successful build (e.g. when the LaTeX
container can't mount). Fix the engine availability the error names; never trust
a stale `manuscript.pdf`.

**Dependency check shows a tool as missing although the binary exists**: it runs
`<tool> --version`; a container that cannot be mounted or a broken shim fails here.

## What is left out of the PDF

A new project holds sample texts. The PDF holds only what somebody wrote:

- A section is left out, with its heading, while it is empty (under a heading of
  the template) or still equal to the template's sample text. One changed word
  prints it. This is true for the declarations too: never leave the sentence
  about competing interests to the template, write it.
- To print a sample text as it is, add the comment line `%% keep` under its
  heading.
- The example figures and tables are left out while their caption is unchanged
  and they have no picture or data of their own.

The compile log names the sections (`Left out of the PDF, nobody wrote it yet`),
and so does the line above the PDF in the editor.
