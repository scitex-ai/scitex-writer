# AI Agent Guide for SciTeX

Complete guide for AI agents to create scientific manuscripts using SciTeX Writer.

## Quick Start

```bash
scitex-writer create-project ./my-paper
cd ./my-paper/.scitex/writer
scitex-writer compile-manuscript
```

The output is `01_manuscript/manuscript.pdf`. When a previous build can be
compared, the diff is `01_manuscript/manuscript_diff.pdf`. Paths below are
relative to this workspace.

## Project to Manuscript Workflow

### 1. Link Research Assets

Use symlinks to maintain single source of truth (don't copy):

```bash
# Link figures
ln -s ~/proj/my-research/scripts/analysis/output/fig1.png \
      01_manuscript/contents/figures/caption_and_media/01_simulated_temperature.png

# Link tables
ln -s ~/proj/my-research/data/results/performance.csv \
      01_manuscript/contents/tables/caption_and_media/01_performance.csv

# Link diagrams
ln -s ~/proj/my-research/docs/workflow.mmd \
      01_manuscript/contents/figures/caption_and_media/02_workflow.mmd
```

### 2. Write Content

Edit files in `01_manuscript/contents/`:

```latex
% introduction.tex
\section{Introduction}
This example compares two simulated temperature sensors.

% Reference figures
As shown in Figure~\ref{fig:01_simulated_temperature}...

% Citations (from 00_shared/bib_files/bibliography.bib)
Use \cite{example-key} after adding that key to the bibliography.
```

Note: Bibliography is 00_shared:
- Edit: `00_shared/bib_files/bibliography.bib`
- Used by: manuscript, supplementary, revision

### 3. Add Figure Captions

Create `01_manuscript/contents/figures/caption_and_media/01_simulated_temperature.tex`:

```latex
\caption{\textbf{Simulated temperature readings.}
(A) Readings from sensor A.
(B) Readings from sensor B.}
```

### 4. Compile

```bash
scitex-writer compile-manuscript  # Everything handled automatically
```

## File Naming Rules

### Suggested Numbered Names

**Figures**: `XX_descriptive_name.{jpg|png|tif|mmd}`
- XX = two-digit number (01, 02, 03...)
- descriptive_name = lowercase with underscores
- Example: `01_simulated_temperature.png`

**Tables**: `XX_descriptive_name.csv`
- XX = two-digit number
- descriptive_name = lowercase with underscores
- Example: `01_simulated_readings.csv`

**Captions**: Same name with `.tex` extension
- `01_simulated_temperature.tex` (figure caption)
- `01_simulated_readings.tex` (table caption)

### LaTeX Citation Syntax

```latex
\cite{key}           % (Author Year)
\cite{key1,key2}     % (Author1 Year1; Author2 Year2)
\citet{key}          % Author (Year)
\cite{key}          % (Author Year)
```

## Manuscript Structure

### Directory Layout

```text
.scitex/writer/
├── 00_shared/
│   ├── authors.tex
│   ├── title.tex
│   ├── keywords.tex
│   └── bib_files/bibliography.bib
├── 01_manuscript/
│   ├── base.tex
│   └── contents/
│       ├── abstract.tex
│       ├── introduction.tex
│       ├── methods.tex
│       ├── results.tex
│       ├── discussion.tex
│       ├── figures/caption_and_media/
│       └── tables/caption_and_media/
├── 02_supplementary/
├── 03_revision/
└── config/
```

### Content Sections

Each content file should follow LaTeX structure:

```latex
\section{Introduction}
First paragraph introduces topic...

\subsection{Background}
Subsection with relevant background...

\subsubsection{Previous Work}
Detailed discussion of related research...
```

## Compilation Options

```bash
scitex-writer compile-manuscript
scitex-writer compile-manuscript --draft --no-diff
scitex-writer compile-manuscript --help
```

A full build processes figures and tables. The draft command uses a faster
build and skips the comparison PDF. Inspect the build output for errors.

## Using with LLMs

### Workflow for Claude, GPT, etc.

1. **Provide context**:
   - For a demonstration, use invented examples. Share research materials only when they are cleared for use with the service.
   - Provide manuscript skeleton or outlines

2. **Request manuscript generation**:
   - Ask LLM to write specific sections
   - Provide example structure for consistency

3. **Content integration**:
   - Save LLM output to appropriate `.tex` files
   - Link figures/tables as described above

4. **Iterative refinement**:
   - Request revisions through manuscript comments
   - Use diff feature to track changes
   - Iterate until publication-ready

### Example Prompt

```
Draft a LaTeX introduction for an invented comparison of two temperature sensors.

Requirements:
- Use LaTeX formatting
- Include references to Figure 1 and Table 1
- 500-700 words
- Research context: simulated readings, with no real observations

Structure:
- Motivate the problem (2 paragraphs)
- Review existing methods (2 paragraphs)
- State our approach (1 paragraph)
```

## Figure Workflow

### Adding Figures for LLM Processing

1. **Choose a figure**: use a PNG of invented temperature readings.

2. **Link to manuscript**:
```bash
ln -s /path/to/simulated_temperature.png \
      01_manuscript/contents/figures/caption_and_media/01_simulated_temperature.png
```

3. **Create caption** (LLM can help):
```latex
% File: 01_simulated_temperature.tex
\caption{\textbf{Simulated temperature readings.}
(A) Readings from sensor A.
(B) Readings from sensor B.}
% width=0.9\textwidth
```

4. **Reference in text**:
```latex
Figure~\ref{fig:01_simulated_temperature} shows...
```

## Table Workflow

### Adding Tables for LLM Processing

1. **Use invented readings** (CSV format):
```csv
Sensor,MeanTemperatureC,ReadingCount
A,20.1,10
B,20.4,10
```

2. **Link to manuscript**:
```bash
ln -s /path/to/results.csv \
      01_manuscript/contents/tables/caption_and_media/01_results.csv
```

3. **Create caption**:
```latex
% File: 01_results.tex
\caption{\textbf{Simulated sensor readings.}
Mean temperature and number of readings per sensor.}
% alignment=auto
% fontsize=small
```

4. **Reference in text**:
```latex
Table~\ref{tab:01_results} presents...
```

## Version Control

### Track Manuscript Changes

When a previous build can be compared, a full build produces:
```
01_manuscript/manuscript_diff.pdf      # Shows all changes
01_manuscript/manuscript.pdf # Current version
```

### Git Integration

```bash
git add 01_manuscript/contents/*.tex
git commit -m "Update results section with new analysis"
git diff HEAD~1  # See what changed in this commit
```

## Troubleshooting

### Common Issues

**Figure not appearing**
- Check file path and naming
- Verify .PNG and .TEX files have same base name
- Examine the compile output and the LaTeX log

**Bibliography errors**
- Ensure `00_shared/bib_files/bibliography.bib` is valid
- Verify all \cite{} keys exist in bibliography
- Run `scitex-writer compile-manuscript` again if keys were added

**Compilation fails**
- Check for LaTeX syntax errors in content
- Verify all linked files exist
- Check disk space
- Review console output for specific errors

**Symlinks not working**
- Use absolute paths: `/full/path/to/file`
- Verify source files exist before creating link
- Check link with: `ls -l <link_name>`

## Advanced Features

### Custom LaTeX Templates

Override default styling by editing files in `00_shared/latex_styles/`:
- Document class options
- Color schemes
- Font selections
- Page layout parameters

### Bibliography Management

Add citations from BibTeX format:
```bibtex
@article{Smith2023,
  author = {Smith, John},
  title = {Article Title},
  journal = {Journal Name},
  year = {2023}
}
```

### Supplementary Materials

Create additional documents in `02_supplementary/`:
- Same structure as main manuscript
- Cross-references to main document
- Separate compilation

## Resources

- See `01_GUIDE_CONTENT_CREATION.md` for detailed figure/table guide
- See the [quick start](01_GUIDE_QUICK_START.md) for the workspace layout
