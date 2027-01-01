# SciTeX Writer (<code>scitex-writer</code>)

<p align="center">
  <a href="https://scitex.ai">
    <img src="https://raw.githubusercontent.com/scitex-ai/scitex-writer/develop/docs/scitex-icon-navy-inverted.png" alt="SciTeX Writer" width="80">
  </a>
</p>

<p align="center"><b>LaTeX manuscript compilation with automatic versioning, diff generation, verifiable claims and cross-platform reproducibility.</b></p>

<p align="center">
  <a href="https://scitex-writer.readthedocs.io/">Full Documentation</a> · <code>uv pip install "scitex-writer[all]"</code>
</p>

<!-- scitex-badges:start -->
<p align="center">
  <a href="https://pypi.org/project/scitex-writer/"><img src="https://img.shields.io/pypi/v/scitex-writer?label=pypi" alt="pypi"></a>
  <a href="https://pypi.org/project/scitex-writer/"><img src="https://img.shields.io/pypi/pyversions/scitex-writer?label=python" alt="python"></a>
  <a href="https://scitex-writer.readthedocs.io/"><img src="https://img.shields.io/readthedocs/scitex-writer?label=docs" alt="docs"></a>
</p>
<p align="center">
  <a href="https://github.com/scitex-ai/scitex-writer/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/scitex-ai/scitex-writer/ci.yml?branch=develop&label=tests" alt="tests"></a>
  <a href="https://github.com/scitex-ai/scitex-writer/actions/workflows/sdist-wheel-import-on-ubuntu-py3-12.yml"><img src="https://img.shields.io/github/actions/workflow/status/scitex-ai/scitex-writer/sdist-wheel-import-on-ubuntu-py3-12.yml?branch=develop&label=install-check" alt="install-check"></a>
  <a href="https://codecov.io/gh/scitex-ai/scitex-writer"><img src="https://img.shields.io/codecov/c/github/scitex-ai/scitex-writer/develop?label=cov" alt="cov"></a>
</p>
<!-- scitex-badges:end -->

---

## Problem and Solution

| # | Problem | Solution |
|---|---------|----------|
| 1 | **Fragile builds** — bibliography, figures, tables and cross-references each fail in their own way, and "it compiles on my machine" does not survive Linux, macOS, WSL2 and HPC. | **One command** — `scitex-writer compile-manuscript` picks an engine (Tectonic, latexmk or 3-pass), converts figures and tables, and archives the previous version with a `latexdiff` PDF. |
| 2 | **Stale references** — a renumbered figure leaves `\ref{}`s that silently print `??`. | **Pre-submission checks** — `scitex-writer check-references`, `check-limits` and `check-citation-trust` catch dangling references, over-length sections and unverifiable citations. |
| 3 | **Uncheckable claims** — a paper says "t(58) = 2.34, p = .021" and a reviewer cannot trace it. | **Verifiable claims** — each `\vclaim{id}` is registered in the scitex-clew store with its source and value-checked before every compile. |

## Quick Start

After [installing Writer, LaTeX, and yq](#installation), run the shell and
Python examples from the directory where you want to create `my-paper`.
If Git reports `Author identity unknown`, set your name and email with
`git config --global user.name "Your Name"` and
`git config --global user.email "you@example.com"` before creating the project.

```bash
scitex-writer create-project ./my-paper     # workspace at ./my-paper/.scitex/writer
scitex-writer compile-manuscript -p ./my-paper
scitex-writer gui open ./my-paper            # browser editor with PDF preview
```

```python
import scitex_writer as sw

sw.compile.manuscript("./my-paper", draft=True)    # fast single pass
sw.export.manuscript("./my-paper/.scitex/writer")  # arXiv-ready tarball
```

## Demo

<p align="center">
  <img src="https://raw.githubusercontent.com/scitex-ai/scitex-writer/develop/docs/demo-manuscript-light.png" alt="Compiled manuscript" width="380"/>
</p>
<p align="center"><sub><b>Figure 1.</b> Compiled manuscript preview. A dark-mode build is available with <code>SCITEX_WRITER_DARK_MODE=true</code>.</sub></p>

<p align="center">
  <img src="https://raw.githubusercontent.com/scitex-ai/scitex-writer/develop/docs/demo-gui-light.png" alt="Browser editor" width="380"/>
</p>
<p align="center"><sub><b>Figure 2.</b> Browser editor with file tree, section preview and compilation controls.</sub></p>

<p align="center">
  <a href="https://scitex.ai/demos/watch/scitex-writer/">
    <img src="https://raw.githubusercontent.com/scitex-ai/scitex-writer/develop/examples/scitex-writer-v2.2.0-demo-thumbnail.png" alt="Demo video (click to watch)" width="600"/>
  </a>
</p>
<p align="center"><sub><b>Figure 3.</b> <a href="https://scitex.ai/demos/watch/scitex-writer/">Demo video</a>: an AI agent compiling a manuscript with scitex-writer.</sub></p>

### Open a Writer manuscript offline with Live Paper

Compile Writer’s sample manuscript, then open the PDF in a browser from a single HTML file.

<p align="center">
  <img src="https://raw.githubusercontent.com/scitex-ai/scitex-writer/develop/docs/live-paper-390-pypi-0.5.80.png" alt="Live Paper displaying a one-page Writer sample at a screen width of 390 pixels" width="390"/>
</p>
<p align="center"><sub><b>Figure 4.</b> A sample manuscript in Live Paper 0.5.80 at 390 px.</sub></p>

Follow the [Writer setup instructions](https://scitex-writer.readthedocs.io/en/latest/installation.html) for TeX, yq and Git.
Start in an empty directory with your Python environment active.

```bash
pip install scitex-writer==2.66.0 scitex-live-paper==0.5.80
scitex-writer create-project ./my-paper
scitex-writer compile-manuscript -p ./my-paper
mkdir ./bundle
cp -f ./my-paper/.scitex/writer/01_manuscript/manuscript.pdf ./bundle/manuscript.pdf
printf '[]\n' > ./bundle/claims.json
scitex-live-paper render ./bundle --out ./site --single-file-viewer ./paper.html
cmp ./bundle/manuscript.pdf ./site/manuscript.pdf
```

Double-click `paper.html` to view the sample offline.
If `cmp` exits with status 0, the exported PDF matches the input byte for byte.
The empty `claims.json` list means this example checks no claims in the manuscript.

## Installation

```bash
uv pip install "scitex-writer[all]"
```

`pip install scitex-writer` gives the compile engine; `[all]` adds the desktop
GUI window, scitex-scholar citation checks and scitex-clew claims. Requires
Python >= 3.10, a LaTeX toolchain, and a working `yq` on `PATH`.

On Ubuntu or Debian, run the apt command printed below as root or with `sudo`.
If the command omits `yq`, install it separately before compiling. The YAML
check should print `ready`.

```bash
scitex-writer list-deps --apt
sudo apt-get install -y yq jq       # if yq is missing from the printed command
printf 'writer: ready\n' | yq -r '.writer'
scitex-writer list-engines
```

If Writer reports missing LaTeX tools, install the packages printed by
`scitex-writer list-deps --apt` and retry. On macOS, use `brew install yq`.
On other systems, install [Go yq](https://github.com/mikefarah/yq#install).

`pip install -U scitex-writer` upgrades the compile engine for every project;
projects carry no engine copy. `scitex-writer update-project` previews template
updates (`--yes` applies). [Installation guide](https://scitex-writer.readthedocs.io/en/latest/installation.html)

## Architecture

```mermaid
flowchart TB
    subgraph Surfaces["Surfaces"]
        CLI["CLI<br/><code>_cli/</code>"]
        MCP["MCP tools<br/><code>_mcp/</code>"]
        Web["Django editor + viewer<br/><code>_django/</code>"]
        Rest["REST API<br/><code>_rest/</code>"]
    end
    subgraph Engines["Engines"]
        Compile["Compile<br/><code>_compile/</code>"]
        Bib["Bibliography<br/><code>bib.py</code>"]
        Claim["Claims<br/><code>claim.py</code>"]
        Export["Export / arXiv<br/><code>export/</code>"]
        Migrate["Migration<br/><code>migration/</code>"]
    end
    subgraph Model["Project model"]
        DC["<code>_dataclasses/</code>"]
        Proj["<code>_project/</code>"]
    end
    Surfaces --> Engines
    Engines --> Model
    Engines -.optional.-> Ports["<code>_ports/</code><br/>scholar · thumbnails"]
```

<p align="center"><sub><b>Figure 4.</b> Layered architecture: surfaces delegate to engines, engines read the project model; optional sibling packages are reached through <code>_ports/</code>.</sub></p>

A project is a directory whose workspace lives at `<project>/.scitex/writer/`:
`00_shared/` (title, authors, `.bib` files), `01_manuscript/`,
`02_supplementary/`, `03_revision/` (each with `contents/` for sections,
figures and tables) and `config/`. Pair figures with a caption `.tex` file.
The manuscript pipeline processes PNG, JPEG (`.jpg`), TIFF, and Mermaid figures.
Export vector artwork to PNG before adding it. Tables use CSV and a caption.
When a previous build is available, a full compile can archive it and produce
a `latexdiff` PDF. Use `--no-diff` to skip the comparison.
[Figures and tables](https://github.com/scitex-ai/scitex-writer/blob/develop/src/scitex_writer/_skills/scitex-writer/12_figures-and-tables.md) ·
[Compilation](https://github.com/scitex-ai/scitex-writer/blob/develop/src/scitex_writer/_skills/scitex-writer/10_compilation.md) ·
[Claims](https://github.com/scitex-ai/scitex-writer/blob/develop/src/scitex_writer/_skills/scitex-writer/13_claims.md)

## Five Interfaces

<details open>
<summary><strong>Python API</strong> — <code>import scitex_writer as sw</code></summary>

<br>

```python
sw.compile.supplementary("./my-paper")
sw.compile.revision("./my-paper", track_changes=True)

ws = "./my-paper/.scitex/writer"                 # these take the workspace, not the project root
sw.tables.add(ws, "results", "a,b\n1,2", "Results summary")
sw.figures.add(ws, "fig01", "./plot.png", "My figure")
sw.bib.merge(ws)                               # merge + deduplicate .bib files

sw.guidelines.get("abstract")                  # IMRAD writing guidance
```

`scitex-writer list-python-apis` prints the full surface.

</details>

<details>
<summary><strong>CLI</strong> — <code>scitex-writer</code></summary>

<br>

From the same directory as Quick Start, use the project path and supply your own example files.

```bash
scitex-writer --help-recursive                  # every command
scitex-writer compile-supplementary -p ./my-paper
scitex-writer compile-revision -p ./my-paper
scitex-writer export-manuscript ./my-paper
scitex-writer bib list-entries -p ./my-paper
scitex-writer figures add -p ./my-paper fig01 plot.png "Caption"
scitex-writer tables add -p ./my-paper results data.csv "Caption"
scitex-writer guidelines show-abstract -d draft.tex
```

The repository also ships `make manuscript` / `make revision` targets and
`compile.sh` for compiling the repository template from a checkout.

</details>

<details>
<summary><strong>MCP Server</strong> — <code>scitex-writer mcp start</code></summary>

<br>

`writer_*` tools for agents: project, compile, tables, figures,
bibliography, guidelines, claims, checks, export, migration and skills.
`scitex-writer mcp list-tools` lists them; `scitex-writer mcp install` prints
the Claude Desktop configuration.

**[MCP tool reference](https://github.com/scitex-ai/scitex-writer/blob/develop/docs/MCP_TOOLS.md)**

</details>

<details>
<summary><strong>Web editor and REST API</strong> — <code>scitex-writer gui open</code></summary>

<br>

The browser editor previews the selected section separately from full-manuscript
compilation; its PDF pane uses scitex-live-paper's PDF provider.
`scitex-writer gui open --desktop` opens it in a desktop window. The same
Django app and the `writer` REST plugin mount on a SciTeX hub through the
`scitex.apps` and `scitex.apis` entry points.
[Mounted editor](https://github.com/scitex-ai/scitex-writer/blob/develop/src/scitex_writer/_skills/scitex-writer/18_mounted-editor.md) ·
[Host boundary](https://github.com/scitex-ai/scitex-writer/blob/develop/docs/GUI_HOST_BOUNDARY.md) ·
[Documentation review](https://github.com/scitex-ai/scitex-writer/blob/develop/docs/DOCS_REVIEW.md) ·
[CI release contract](https://github.com/scitex-ai/scitex-writer/blob/develop/docs/CI_RELEASE_CONTRACT.md)

</details>

<details>
<summary><strong>Skills</strong> — <code>scitex-writer skills list</code></summary>

<br>

Workflow pages for agents: compilation, bibliography, figures and tables,
claims, pre-submission audit, and IMRAD writing guides.

```bash
scitex-writer skills list
scitex-dev skills export --package scitex-writer   # install for Claude Code
```

[Skill pages](https://github.com/scitex-ai/scitex-writer/blob/develop/src/scitex_writer/_skills/scitex-writer/SKILL.md)

</details>

## SciTeX Ecosystem

```mermaid
flowchart LR
    scholar["scitex-scholar"] -->|citation verdicts<br/>verify_cites| writer["<b>scitex-writer</b>"]
    writer -->|claims: add_claim,<br/>value checks| clew["scitex-clew"]
    writer -->|manuscript bundle| lp["scitex-live-paper"]
    lp -->|PDF provider<br/>frontend package| writer
    sdk["scitex-sdk"] -->|Django host,<br/>GUI shell| writer
```

<p align="center"><sub><b>Figure 5.</b> scitex-writer and the packages it is most often used with.</sub></p>

- **scitex-scholar** resolves citations; `check-citation-trust` calls its `verify_cites` and fails loudly when scholar is not installed.
- **scitex-clew** is the single claim store. Writer registers each `\vclaim` there and reads it back for value checks; `00_shared/claims.json` is only a derived export of that store.
- **scitex-live-paper** renders the published paper from the bundle whose layout writer owns. It does not import writer; writer's editor uses its PDF provider through a writer-owned adapter.
- **scitex-sdk** owns the Django host, standalone launcher and shared UI shell that the editor runs in.

## Part of SciTeX

`scitex-writer` is part of [**SciTeX**](https://scitex.ai).

>Four Freedoms for Scientific Research
>
>0. The freedom to **run** your research anywhere — your machine, your terms.
>1. The freedom to **study** how every step works — from raw data to final manuscript.
>2. The freedom to **redistribute** your workflows, not just your papers.
>3. The freedom to **modify** any module and share improvements with the community.
>
>AGPL-3.0 — because we believe research infrastructure deserves the same freedoms as the software it runs on.

<sub>The Writer icon in the "Compiled with SciTeX Writer" footer is Font Awesome Free "file-pen" by Fonticons, Inc., CC BY 4.0. The icons of the phone layout (`phone-icons.ts`) are the SVG files of Font Awesome Free 6.7.2, solid, by Fonticons, Inc., CC BY 4.0 (licence for both: `src/scitex_writer/_assets/FONT_AWESOME_FREE_LICENSE.txt`).</sub>

---

<p align="center">
  <a href="https://scitex.ai" target="_blank"><img src="https://raw.githubusercontent.com/scitex-ai/scitex-writer/develop/docs/scitex-icon-navy-inverted.png" alt="SciTeX" width="40"/></a>
</p>
