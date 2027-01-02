# Changelog

All notable changes to SciTeX Writer will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [2.68.0] - 2027-01-02

### Added

- Under each comment beside the PDF there is a box to answer. An open page shows what others
  answer within seconds, and the PDF button says how many are new.
- Before a site stops its server it can have every shared text saved, and hears which could not
  be (`save_and_close_rooms` in `scitex_writer._django.live_editing`).
- Who may only read a paper is told so above the text, and whom to ask, and sees its whole PDF as
  it was made last.
- The PDF of the whole paper is made by itself when "whole paper" is chosen and the text has
  changed since the last one. The earlier PDF is shown meanwhile, the button goes first, and it
  ends when the page is left. Off unless a site sets `SCITEX_WRITER_COMPILE_BY_ITSELF=1`; it needs
  compile places.
- Figures and tables can appear near their first reference in the manuscript with
  `float_placement: inline`.
- A proposed change is shown in its place in the text: words that go out in red, new ones in green,
  with buttons to take it or to leave the text as it was. Taken words go into the text itself. Each
  change is decided by itself, also after somebody typed elsewhere. The list of proposals leads
  to that place instead of taking them itself.
- One switch at the top, "PDF | Edit", on the phone and on a wide screen: the other side opens at
  the section that was read or edited, also in the PDF of the whole paper. On the phone it takes the
  place of two buttons of the bar below. On a wide screen "Edit" keeps the PDF beside the text.
- Agents propose such a change with `scitex-writer sections propose` or `writer_sections_propose`.

### Fixed

- The button for the PDF is no longer refused while a PDF made by itself is still ending: the page
  asks again. An older question that fails meanwhile does not mark the new PDF as old.
- Section previews refresh when linked pictures, preamble files, or nested TeX inputs change.
  Pictures arrive at the preview worker under their original project names.
- Who may only read a paper was told "You are signed out" when a PDF was asked for.
- The page for a paper that does not open speaks the reader's language, and says what somebody
  who was invited can do.
- The engine `tectonic` makes a PDF again. It was called with an option that Tectonic refuses, so
  `auto` always fell back to `latexmk`, and with Tectonic alone there was no PDF.
- Who saved the first words into the legend of a figure's panel while the paper was being
  compiled could lose them.

### Changed

- The source maps of the editor page are no longer in the repository (51 MB); the build makes them.

## [2.67.0] - 2027-01-01

### Added

- Somebody proposes another wording of a paragraph, from the text or from a comment, and
  a person accepts or refuses it. A changed line with a number must name the checked
  result it comes from. A proposal made on an older text is not accepted, and every
  accepted text can be read again later.
- Authors approve one version of the paper on the page. One changed letter makes
  another version, open again for everybody. While somebody who was asked has not
  approved, the export for a submission is refused and names who is missing.
- `scitex-writer comments read|answer` and the MCP tools of the same names: an agent
  reads the comments of a paper on a site and answers them, over the address people use
  and with the rights of its account. An answer names the account and that an agent
  wrote it.
- Comments beside the PDF stay with the paper. They are there after the window was
  closed, and everybody who can open the paper sees them with the name of who wrote
  them. Only who wrote a comment changes or deletes it; everybody who may write says
  that it is done. A mark made on an earlier PDF is named as that, as its place may
  have moved. What could not be saved is said, and sent again. The menu of the
  PDF speaks Japanese on a Japanese page.
- On a phone the editor has one bar above and one below. Contents, Text, PDF and
  More are the four places. The sections stand in the order of the paper, the PDF
  is as wide as the screen, and every other control is under More. The wide page
  stays as it was. The language of the text is a globe there, and the name of the
  open section stands in a box, as something to choose.
- A paper opens at the section where this person was last in this browser.
- A page that cannot save or open because the person is signed out says so at
  once, and stays in the section of before, which can be written on. After signing
  in it opens the same document and section with the text.
- A text that neither the server nor the browser can keep is not left by a click on
  another section: the page stays, and says that the text is to be copied.
- A paper with a Japanese text opens with it on a Japanese page, until the person
  chooses another language.
- A paper can say that no person edits its original (`master: ai` below `languages`
  in `config.yaml`). The page calls it the SSOT and shows it only; people write
  English, Japanese, or any other language of the paper. Every address refuses a
  person's save into it, and a program with a key still writes it.
- `scitex-writer languages list-waiting-papers FOLDER` tells a server which papers have
  something for an agent to carry into the original, once nobody typed for a while.
- `scitex-writer languages list-changes` and `mark-in-step`, also as MCP tools, tell
  an agent what people changed in a language and the original has not got yet.
- A paper can be shown in another language it is written in (`config.yaml`:
  `languages: {original: en, others: [ja]}`), section by section, and each
  language has its own PDF: the page makes and shows the one of the text shown,
  and so does `scitex-writer compile manuscript --language ja`. It is kept beside
  the original's as `manuscript.ja.pdf`. Figures, tables, numbers and references
  are the original's, and so is every text nobody has translated yet. The
  original stays as it is. "Table", "Figure", "Abstract"
  and the line of counts are Japanese there, and the counts are of characters.
- A server can let one person at a time edit a section
  (`SCITEX_WRITER_HOLD_SECTIONS=1`). Without the setting nobody has to wait: who
  saves second is told, and both texts are kept. With it, the editor says who is
  editing a section now, and since when. The section can
  be read meanwhile, and taken over after one question. The other side is told,
  its saving stops, and its unsaved text stays on the screen. A hold begins with
  the first typed character. It ends when the section is left, 90 seconds after
  the last sign of the page, or after 10 minutes without typing. Two sections do
  not disturb each other.
- An agent joins people who write in a section on a site, with its own cursor and
  under the name of its account: `scitex-writer sections read` and `write`, the
  same in Python (`scitex_writer.sections`) and as MCP tools. It names the words to
  write behind or to replace, and ends when the text is in the file. `write` needs
  `--yes`; with `--dry-run` it only looks whether the words fit there. The key
  stands in `SCITEX_WRITER_KEY`.
- When another program removes words that somebody typed, the page says so, and the
  text of before can be opened there by who may write.
- Who comes back to a section is told how much others changed since they last read
  it. The History pane shows the new and the removed words, who changed them and
  when, and compares with any earlier text by a slider. "Read up to here" is kept
  for each account. It needs no git, and only who may write sees it, because
  removed words are in it.
- Several people, and their agents, can write in one section at the same time and
  see each other's names and cursors. The cursors of agents can be hidden. Undo
  takes back the own letters only. A site turns it on by putting
  `scitex_writer._django.live_editing.with_live_editing` around its live
  connections, and needs pycrdt (in the extra `all`) and one server process
  that keeps connections open. Without it nothing changes. The file stays the truth:
  edits made outside are merged in.
- For agents and scripts: while somebody has the paper open, save through the Writer
  (`scitex-writer sections write`), not straight into the section file. A program that
  writes the file in the same moment as a save can lose a word on either side.
- `scitex-writer remove-old-rooms FOLDER` removes what co-editing kept of sections
  nobody opened for 7 days, for a server to do every night.
- `scitex-writer check-editing FOLDER` says whether files below a folder are being
  edited now.
- On a Japanese page the controls, the save state, the rail beside the text, the
  menu of the PDF and the names of the sections are Japanese.
- The comment panel beside the PDF says that comments are only in this window, and
  the page asks before it is closed with comments that were not exported.
- With that setting programs and agents follow the same rule: a save on a file somebody is editing
  is refused with `file_in_use` (HTTP 423, or the answer of the tool), with the
  time when the hold ends, and nothing is written. Only a person can take over.

### Changed

- "Compile" makes what is chosen in the list of sections: the section, or the whole
  paper. In 2.66.0 it always made the whole paper.
- The language of the text follows the page at each visit. A choice in the menu holds
  for this visit; it was kept for the next one before.
- Figures and tables are cards with a picture, dragged into the text or put in with
  Enter. A click changes nothing. A figure of the project is added where it is dropped.
- `tables.add` and `figures.add` (Python, MCP and command line) no longer replace
  a table or figure when no `version` is sent. They make a new one only, and a
  taken name is refused (`file_changed`). `figures.list` gives the versions too,
  and the command line takes `--version`.
- When a file was changed elsewhere, the comparison opens at the first difference,
  and "Save my side" keeps the other text as a copy first. Words of an earlier visit
  are asked about in a line beside the text, which stays as it is now.
- That comparison takes own deletions as well, keeps what is typed in it while it is
  open, and always has the words of others in it. What a person takes out of theirs
  is saved as a copy when nobody can say what the kept text began from.
- A kept text that only lacks words of the section is told in one line, and can be kept
  as a copy. Paragraphs stay apart where words between them go, and kept words that
  arrive during the comparison stand there once.
- Sections with thousands of words are typed in and compared without a pause.
- A page that is open while the site gets a newer one says so, and loads it when asked,
  after the text is saved or kept.
- `SCITEX_WRITER_PERSON_NAMES` lets a site name its people for the browser, so unsaved
  words are found again after its key changed.
- `.envrc` is now a local file that Git ignores; the repository no longer carries one.
- `pip install "scitex-writer[all]"` also brings `channels` and `daphne`, which the local
  trial server for writing together needs, and `scitex-cards`.

### Fixed

- Who compared two texts and saved the own one, while somebody else wrote just then, got
  the words taken over from the other person twice.
- `pip install 'scitex-writer[all]'` brings what `scitex-writer sections` needs. The
  command asked for this install, and it did not help.
- A paper in which no `runtime` folder can be made opens and saves. Proposals are not
  available there.
- When the account may not write in a paper's `runtime` folder, a save says so and what to
  do. The text on the server stays as it was.
- When a file to import is refused, the reason stays on the page. It could vanish when the
  papers of the project were listed only after it.

## [2.66.0] - 2026-12-31

The public 2.66.0 release includes the changes listed under 2.64.0 and 2.65.0.

### Added

- **`check-pdf-layout FILE` finds faults a reader sees at once:** it reads the finished PDF, so it also works for
  papers that were not made with LaTeX. `ERROR` is what the positions prove (text off the page, letters on top of
  each other, a squeezed table column) and gives exit code 1. `LOOK` lists pages to open and judge, such as a
  possible heading alone at the foot of a page or a last page with one or two lines, and never fails, not even
  with `--strict`. Also `checks.pdf_layout()`.

- The onboarding test installs Writer from PyPI on a clean GitHub runner and compiles a sample manuscript.
  The installation guides cover Git identity, TeX and yq.

### Fixed

- Creating a project in an existing empty directory uses that directory.
- MCP JSON output stays machine-readable.
- PDF figure export uses PDFium and handles page rotation and the full page box.
- The PyPI README links to the published documentation.

## [2.65.0] - 2026-12-27

### Added

- **The editor opens a paper in its other languages:** beside the section list one chooses, for example, `English` or
  `日本語`. The same section stays open, and what is saved goes to `languages/ja/`; the original stays as it is. A section
  without a translation is marked and opens the original. The choice is shown only when `config.yaml` names another
  language, and it is kept for the next visit. "Compile" makes the PDF of the language shown,
  and the PDF pane and the download give that one.
- **A translation has its own PDF:** `compile manuscript --language ja` (also `compile supplementary`, the
  Python functions and the MCP tools) builds the paper with `languages/ja/` laid over it and keeps the result
  as `manuscript.ja.pdf` beside the original's. A text without a translation is the original's. The build
  runs in a temporary copy, so none of the paper's own files change. The foot of its pages names the same version of
  the paper as the original's, and `logs/compile-events.jsonl` tells of it with its language.
- **`check-languages` compares a paper with its translations:** a translation lies in `languages/<lang>/`,
  under the same paths as the paper, and `config.yaml` names it (`languages: {original: en, others: [ja]}`; a language is
  named by its code).
  The check goes paragraph by paragraph: a value, citation, reference or float that only one side has is
  an error; a paragraph that changed on one side since both were confirmed is named as behind. It cannot
  tell whether a translation is right. Also `checks.languages()` and `writer_checks_languages`.

- **Every page says which draft it is:** `Draft v0.7, 2026-12-26 16:38` at the foot, on the left. The
  version is the paper's git tag; without a tag the line holds date and time. It moves no text. On by
  default; for the submission set `paper_version: false` in `config.yaml`.

### Changed

- **Long numbers in a table made from a CSV have thousands separators:** 1000 is printed as 1,000 and
  21212 as 21,212. Only the look changes, no digit does. Left as written: the first column (names of
  rows), columns headed ID, year, date, seed, job and the like, columns that could be years, and
  cells with LaTeX or math.

### Fixed

- **An Excel number keeps the zeros Excel shows:** a cell shown as 0.40 is printed as 0.40, no longer as
  0.4. Zeros are only added; a number with more digits than Excel shows is not rounded.

## [2.64.0] - 2026-12-26

Not published as a separate PyPI release.

### Fixed

- **Tables made from a CSV printed rounded numbers; look at the papers you made with 2.0.0 to 2.63.0,
  also those already sent.** Decimal numbers were cut to three places without a word: p = 0.04996
  became 0.05. A number below 0.01 got three figures (0.0012345 became 1.23e-03), and a column was
  filled with zeros (0.5 became 0.50). **Zeros at the end were lost as well: 0.40 became 0.4.** A table
  now prints the numbers of its CSV as they are written, 0.40 as 0.40, and those of an Excel sheet as
  they are stored: a cell that Excel shows as 0.40 but stores as 0.4 is still printed as 0.4.
  - **Find them**: `scitex-writer check-printed-numbers` names file, line, the number as written and as
    it was printed (`cells_changed` in Python and `--json`). A compile says once which tables changed.
  - **Repair it**: compile again with this version; `update-project` is not needed.
  - **To print fewer digits**, round where the CSV is written, for example
    `df.to_csv(path, float_format="%.3f")`. A table with long numbers becomes wider, so its text is
    scaled down more. `table_decimals` now names a column whose numbers have different lengths; with
    the level `error` this stops a compile that passed before.
- `csv2latex` and the preview picture of a CSV show the numbers as they are written, too. Rounding you
  ask for with `float_format` stays.
- **Two numbers in a wide table could read as one.** In a table with more than four columns, "24" and
  "512.30" stood 3pt apart and read as 24 512.30; an empty cell beside 3.45 read as minus 3.45. There
  is more room between columns now, most after a number that is followed by text. A column with
  <0.001, 1,234,567, 12.50%, 7.0 ± 1.1 or N/A counts as numbers and stands on the right; 007 and 12-14
  are names and stand on the left. A table with up to four columns has the room it had.
- A table is shrunk until it fits the page, also to letters nobody can read. `check-overflow`, which
  runs with each compile, names a table whose letters are smaller than 6pt (`overflow.min_font_pt`) and
  says what to do. With the level `error` this stops a compile that passed before.
- **Look beside the writer folder of your projects: tables, figures and references may lie there that
  are in no PDF.** `tables add`, `figures add` and `bib add` wrote into `<project>/01_manuscript` and
  `<project>/00_shared` when they were run from the project folder or with `-p <project>`; the compile
  reads `<project>/.scitex/writer`. Listing, archiving, rendering, checks, export and the MCP tools did
  not find the paper there either. Every command, function and MCP tool now finds it as the compile does.
  - **Files that already lie in the wrong place**: each command names them once and gives the line that
    copies these files over. Nothing is moved, and a file with other content on the right side is not replaced.
  - A folder that holds no paper is refused; before, a new `01_manuscript` was made in it.
- `tables add` and `figures add` link a file from the project's `scripts/`, as the editor does, so that
  it reaches the PDF when your code writes it again. Other files are copied; when your setting
  `media_provenance: error` will refuse the copy, the command says so at once and not only the compile.
  The command says in one line that the file is linked, so that you keep it where it is.
- **A table or figure that is a link to a file that is gone stops the compile.** Such a table was missing
  in the PDF without a word, and a figure became a grey picture; for a linked `.jpg` that grey picture
  was even written to the place of your own file in `scripts/`. The compile now names the link, where it
  points and what to do: make the file again with your script, put a copy of it in the place of the
  link, or remove the link when you no longer need it. A link you no longer need stops a compile that
  passed before, also beside a good file of the same name. The same for captions, for a file that
  cannot be read, and in the manuscript, the supplementary and the revision. `tables list` and
  `figures list` name such a link; one of them made `figures list` fail.
- `tables add` with the name of a CSV file that does not exist is an error. The name itself was stored
  as the table.
- The PDF that compares two versions is built with the same container image as the manuscript.
  `scitex-writer compile diff` did not read `paths.texlive_apptainer_sif` in the project's settings and
  took the image in the home folder. When `SCITEX_WRITER_TEXLIVE_APPTAINER_SIF` names no file, this
  command says so now, as a compile does.
- An image in the project's settings that is not there is reported, by a compile and by
  `compile diff`. The image in the home folder was taken without a word.
- A paper with a CSV table was refused without the tool `csv2latex`, which nothing uses. It is not asked
  for any more, nor is `xlsx2csv`.
- An Excel table that cannot be read stops the compile with its file name, what is missing and how to
  install it, in the manuscript, the supplementary and the revision. The short error named neither.
- "Missing required tools" names the tools in the same line, also in the short error of a command.
- `check-overflow` said PASS without a PDF, and after a compile that failed. It says now that there is
  nothing to judge and why; with `--strict` or the level `error` that is an error.
- `check-printed-numbers` says "was printed as" only when a writer up to 2.63.0 is known to have compiled
  the paper in this folder, otherwise "would have been printed as". A compile notes its version for that.
- With Tectonic, a bibliography file may have any name; with `&`, `|`, `[` or `*` in it the name was
  read wrongly.

## [2.63.0] - 2026-12-26

### Fixed

- The check of the TeX tools at the start of a compile starts each container image once. It started the
  container once per tool, all at the same moment. On a busy machine the check was seen to take almost
  three minutes, and once it ended a compile. Which tools were found, and which are missing, is
  reported as before.
- When that check takes too long, the message says so and what to do: compile again, or give it more
  time with `SCITEX_WRITER_TOOL_PROBE_SECONDS`. Such a tool no longer stands under "Missing required
  tools".
- `SCITEX_WRITER_TEXLIVE_APPTAINER_SIF` and `SCITEX_WRITER_MERMAID_APPTAINER_SIF` choose the container
  image, as the message about a missing image advises. The path in the project's settings file replaced
  them. A variable that names no file is reported. On a server nothing changes.
- A paper compiled with Tectonic has its reference list. It was missing, each citation was printed as
  `[?]`, and the compile ended as a success. Figures and your own `.sty` and `.bst` files are found
  now too; before, Tectonic stopped at them.
- With every engine, a compile that prints none of the cited references stops and says so. This can
  stop a project that compiled before: its PDF had no reference list. When only some are missing, the
  compile goes on and names their keys.

## [2.62.1] - 2026-12-25

### Changed

- A release test no longer fails because a busy machine needs longer than ten seconds to delete the
  temporary folder of the job. It has two minutes now. This changes nothing in the package itself.

## [2.62.0] - 2026-12-25

Tagged, not published on PyPI. Its changes reach PyPI with 2.62.1.

### Fixed

- **Numbers were printed rounded; look at the papers you made with any version since 1.0.0
  (2025-10-29), also those already sent.** The template rounded every number in `\num`, `\SI`,
  `\qty`, their lists and ranges (`\numlist`, `\SIrange`, ...), `\ang`, `\tablenum` and `S` columns to
  three figures, without a word: 12345 patients became 12 300, the year 2024 became 2020, 1234.5 mg
  became 1230 mg, and 5 became 5.00. Numbers typed without these commands were not touched, nor were
  numbers with an uncertainty such as `12.345(67)`.
  - **Find them**: `scitex-writer check-printed-numbers -p <project>` lists file, line, the number as
    you wrote it and as it was printed (`--json` for programs; `scitex_writer.rounding` in Python;
    `writer_checks_printed_numbers` for agents). It only reads, and needs no LaTeX. Numbers with
    another value come first, numbers that only got other zeros (5 as 5.00) have their own list.
    Every compile of such a paper names them too. `--counts` (in Python `rounding.count_numbers`)
    gives only how many, without a file name, number or text of the paper.
  - **Repair it**: `scitex-writer update-project <project> --yes`, then compile. The new version alone
    does not repair an existing paper, because it keeps its own `packages.tex`. The update replaces the
    line in `00_shared/latex_styles/` and in the copy of the revision. After it a number has all its
    digits, so a table column can become wider: read your numbers once.
  - A rounding you set yourself stays. To round as before, put
    `\sisetup{round-mode=figures,round-precision=3}` in `00_shared/preamble.tex`.
- `\num{1,234}` is printed as 1.234: siunitx reads the comma as a decimal point. Every compile and
  `check-printed-numbers` name such a number now; write `\num{1234}`. Only numbers with groups of three
  digits are named, and none in a paper that has a decimal comma elsewhere (`0,123` or `1,23`) or that
  sets how siunitx reads or prints a comma.
- `update-project` keeps a `packages.tex` you changed. It was replaced as a whole. Now only the
  template's own line for the rounding is replaced in it, and the packages it lacks are named.
- A compile no longer deletes files because of their names. `response_v2.tex`,
  `supplier_volume.pdf`, `contents/discussion_bak.tex` and a figure `02_subakut.tif` were deleted
  for good at the end of each compile. Only the files LaTeX writes beside the PDF are moved to the
  log folder now. `scitex-writer clean-artifacts` does the same and names the files that look like
  old copies instead of deleting them; its `*_removed` counts are always 0.
- Two different papers are no longer made one in your `bibliography.bib`. A compile took two
  references with the same title and year for one paper, also when their DOIs and authors differed,
  and kept the longer value of each field: of two editorials called "Editorial" (2020) one was lost.
  References with different DOIs, or without DOI but with different authors, are never merged.
  What was already merged is not repaired by itself: look at references that share a title.
- A compile keeps the comments, `@string` lines and order in `bibliography.bib`: it adds new
  references at the end, adds missing fields, and removes a repeated entry. Before,
  it wrote the file anew, sorted and without comments. The file is replaced in one step, so a compile
  that is stopped cannot leave it cut, and Windows line ends stay.
- When one cite key stands for two different papers, the compile stops and names both with their
  files. It kept one of them, called the other a duplicate, and `\cite` printed the wrong paper. This
  can stop a project that compiled before: give one of them another key, or make the entries agree.
- When one key has the DOI of the preprint in one place and the DOI of the journal in another, and
  title and authors are the same, the compile goes on with a warning. It prints the journal version
  and changes neither entry; before, it wrote one DOI over the other in your `bibliography.bib`.
- A compile no longer makes a PDF that lacks text without a word. An `\input` of a file that does not
  exist (a typing slip in its name), that cannot be read as UTF-8, or that inputs itself stops the
  compile and is named. This can stop a project that compiled before: correct the name, or delete the
  line. Files a compile generates may still be absent.
- A file that is input twice is printed twice, as in LaTeX. The second one was left out as a
  "circular reference".
- "Add to manuscript" from Scholar no longer makes a citation print another paper. Beside your
  `hill2020` a new paper got the key `Hill2020`, which BibTeX reads as the same key; it is
  `Hill2020a` now.
- A compile no longer deletes the legend of a figure called `3D_brain` or `03d_reconstruction`. A
  number, a letter and `_` mean a panel of a figure to the writer, so the legend was deleted and the
  figure was not printed, without a word. The legend stays, and the compile says how to rename the
  files. Two pictures `04A_x.png` and `04a_x.png` both stay; the first was renamed over the second.
- Import of a Word paper: a citation number now means the reference with that number, also when one was deleted from the list. Two numbers that are a result ("IQR [2, 5]", "95% CI [2, 4]") and powers ("χ²", "R²") stay as they are. The import lists every number that became a citation, and every number in brackets that did not, for you to check.
- Import of a Word paper: text that was moved while changes were tracked is imported at its new place (it was missing) and counts as a tracked change.
- LaTeX table to CSV: the header, the first and the last row of a table with `\toprule`, `\midrule` and `\bottomrule` are kept (they were dropped and the second row became the header). Merged cells, colours and `\&` are read as well.
- A corrected picture is printed also when its file date is older than the last compile (copied with `cp -p` or `rsync -a`): the writer compares contents, not dates. Where a JPG or PNG that the writer may not have made shows something else than its source, it stays and the compile names it.
- A deleted panel disappears from the composed figure. For panels made by an earlier version the compile names the leftover file to delete.
- Cropping never changes the author's picture: a copy is cropped. A picture put into `jpg_for_compilation/` by hand is not cropped, and the compile says so.
- `manuscript-latest.pdf` (and the one of the supplement and the revision) always shows the PDF of the last compile; in projects with old archives it showed a PDF from long ago.
- Removing a reference (`bib remove`) leaves the comment and the entries behind it, and the rest of the file, exactly as they are. An entry without a closing brace is not removed; the message says so.
- `bib merge` adds new references to `bibliography.bib` and leaves what is there as it is, comments too. A reference that says something else in another file is not taken over; the result names it (`differs`, `message`).
- Two tables (or figures) whose file names begin with the same number: `\scitextab{01}` / `\scitexfig{01}` prints both, and the compile names them. One of them was never printed.
- Claims: the writer warns when a number of a statistic is not printed (a `t` without `df`, `W`, `ci`) and when a template names a field the claim does not have. What is printed has not changed.
- Tables from CSV print names and codes as they are written (`007`, `1e5`, `NA`, long identifiers); decimal numbers are still rounded to 3 places and lined up. A cell `...` is a cell, and the note on omitted rows counts them correctly (it said one too many). An empty cell still prints `--`; `NA` now prints `NA`.
- CSV to LaTeX (`csv_to_latex` in Python, the command line and MCP): special characters of a cell or header are escaped, so `5% lower` no longer hides the rest of the row, and `007` stays `007`. A cell with `$` or a backslash is taken as LaTeX.
- `scitex-writer update-project --yes` works at once on a clean project that still holds engine files of an old version. It removed them and then refused because of "uncommitted changes" that were its own.
- The check of the TeX tools before a compile ends at its time limit (120 s). It waited as long as a
  TeX container left a process behind, for minutes on a busy machine.
- A tool that does not answer cannot hold the search for the tools either: every such question has
  the same limit (`SCITEX_WRITER_TOOL_PROBE_SECONDS`).
- A compile of a paper with many claims no longer waits minutes for each figure. Every figure claim
  rewrote the whole `claims.json`; measured in a project with 2,136 claims: 2 to 3 minutes per
  figure, after the PDF was finished. It is written once now, after the last figure.

## [2.61.1] - 2026-12-25

Not published: its changes are part of 2.62.0 and reach PyPI with 2.62.1.

### Added
- A Japanese paper is counted in characters (文字数): every printed character counts as one,
  punctuation, Latin letters and digits included, white space not. The first page, the compile
  output, `count_words` and `check-limits` say the unit. The first page of such a paper has its line
  in Japanese. Before, `texcount` counted a kana or kanji as one "word" and left out punctuation.
  Papers in other languages are counted in words as before. `limits.unit: characters | words | auto`
  overrides the choice.
- `limits.characters` in `config/config_manuscript.yaml`: the limits of a text counted in
  characters. `limits.words` is not applied to it, and `check-limits` says so.
- `limits.words` and `limits.characters` take any section file: `<name>: 200` for
  `contents/<name>.tex`.

### Changed

- The abstract and the sections open as plain text: the LaTeX lines around it are hidden and stay in the
  file. "Edit as LaTeX" shows them. A sentence says that the sample text can be deleted.
- "Cite" offers a search for a new paper in Scholar when nothing matches.
- After a change is saved, a line above the PDF says that the page shows an older text. Its button makes
  the page again.
- "Compile" makes the whole paper and shows it, also when a section was shown before. A message
  says when the PDF is ready. The choice beside the button still shows one section.
- The part of the editor that saves without overwriting others comes from
  scitex-sdk now, which other apps can use too. Nothing changes on the page, and
  unsaved text a browser already keeps is found. Needs scitex-sdk 0.5.40.
- API: a compile stopped by a time limit answers `writer.time_limit_reached` instead
  of `writer.limits_exceeded`, and says the time. `limit` still names which one.
- `contents/wordcount.tex` has the place for the Japanese line. `update-project` brings it into a
  project whose file nobody changed. A line you changed stays, and the compile says that it may still
  call the characters words.

### Fixed

- Ctrl+A selects the whole text. It went to the start of the line.
- The quick preview in the dark look prints header, footnotes and page number in light letters. They
  were black on dark grey.
- A paper that never ends and is stopped at the processor-time limit says so. It said
  `writer.compile_failed`, as if the text had a mistake.
- In Japanese, the message after a compile that took too long says what to look for.
- The release checks no longer fail on a busy machine: their own Git and shell calls
  have 120 seconds instead of 3 to 7.

## [2.61.0] - 2026-12-25

### Added
- "Import paper" in the editor brings in a finished paper: the ZIP of an Overleaf
  project or of any LaTeX folder, a Word file (`.docx`) or one `.tex` file. Title,
  authors, abstract, keywords, sections in their order, tables, pictures, references
  and the paper's own commands go into the project. The page first says what it found,
  what it would replace and what of the paper does not come along, and asks. A copy of
  every replaced file and of the paper's file stays in `archive/before-import-<time>/`
  of the writer folder. Nothing in the file is run. A file that is damaged, has a
  password, links, paths that leave the project, or too many or too large files is
  refused with one sentence. In English and Japanese; `POST api/import/paper` for
  programs.
- A paper that lies in the project's main folder is offered above the text, by its
  name. `?import_paper=<path>` in the editor's address opens it at once, for a link
  beside the file.
- `scitex_writer.migration.PAPER_SUFFIXES`: the files that can be brought in as a
  paper, `(".zip", ".docx")`. A host asks it before it offers the import.
- A figure of the project takes its caption where it is inserted.
- `00_shared/preamble.tex` (optional): own commands and packages for the full
  compile and for the preview of a section.

### Fixed
- A reference cited from the Scholar library keeps its volume, issue and pages.
- Figures written in the text itself count in the line "2 figures, 1 table, ...".
- "Insert" behind a typed "Figure" adds the number only, not a second "Figure".
- `\includegraphics{figures/leaf.pdf}` finds the file in the main folder of the
  project, in the full compile and in the preview of a section. LaTeX looked for
  it below `.scitex/writer` only. `\input` looks there too.
- A .bib file in the main folder of the project is read. Only files in
  `00_shared/bib_files` were, so an uploaded one left "[?]" in the PDF.
- The messages about a missing file and a missing citation key say where the
  files belong.
- A paper whose pictures are all PDF files no longer fails with "the PDF embeds
  ZERO images".
- `migration.from_overleaf` uses the same reader as the editor. Pictures keep
  the path they have in the paper, so `\includegraphics` finds them; they were
  all moved into `caption_and_media`. It says what was not brought in.
- `GET /api/citation/<key>` answers with what Clew recorded for the entry. It answered `UNVERIFIABLE` for
  every key, because it asked scitex-scholar for a function that does not exist.
- **The PDF outline shows the author's own words in figure and table titles.** A command that prints a
  term (`\method{}`) was dropped from the title: "One , its parts".

## [2.60.2] - 2026-12-25

The changes of 2.60.0 and 2.60.1 on PyPI. Since 2.60.1 only tests changed: they also hold where the package
is found through `PYTHONPATH` alone, without `pip`, and on a busy machine.

## [2.60.1] - 2026-12-25

Tagged, not published on PyPI. Its changes reach PyPI with 2.60.2.

### Changed
- **Settings are read as data.** The engine takes a fixed list of settings from `config/config_*.yaml`
  and uses each value as it is written. A value that cannot be used (a path that begins with `-` or holds
  one of `: $ " \` or a backtick, a number or colour that is none) ends the compile with the name of the setting.
  Variables such as `$HOME` are no longer filled in, except at the start of a container image.
- On a server for its users (`SCITEX_WRITER_CONFINE_LINKS=refuse`), a path setting has to stay in the
  project, and container images and the settings of git come from the server. The standalone editor keeps
  those of the person.
- Comparisons with the history are git's own, without an external program for them.

### Fixed
- When a section stops being shared while somebody types, the cursor and the
  selection stay at their words, and the keys pressed meanwhile stand where they
  were typed. Where that place is not sure, the page asks. The cursor also stays at
  its word when a newer text with other lines above it is shown.
- Several writers in one text: what another program removes from the file is kept
  as a copy (the newest 20 of each text), and a file seen half written is no
  edit. A cursor is passed on only in the form a page draws. A host that does not
  answer within 5 seconds is a no. A paste above 1 MB is saved in the usual way.
- The state of a text that several write is not read or written as a file of the
  paper (`api/file`).
- A language chosen while a section was still opening led to the first section. Now
  the chosen section opens in that language.
- File names with spaces, quotes or other signs reach mermaid, ImageMagick, texcount and the LaTeX programs whole.
- The engine's Python steps use installed modules, also when a file of the same name lies in the project.
- Settings load with one start of `yq` instead of 36, and GNU parallel is not needed for it.

## [2.60.0] - 2026-12-25

Tagged, not published on PyPI. Its changes reach PyPI with 2.60.2.

### Added
- `scitex_writer.claims`: `load_claims`, `add_claims` and `render_claims` for all claims of a workspace, and
  `scitex_writer.compile.finished_jobs` for the PDF compiles of the API that are still kept. A host
  program needs no private module for either any more.
- **Every cited entry is a Clew citation claim.** Before `clew export-tex`,
  the compile registers one citation claim per key the document cites
  (`scripts/python/register_citation_claims.py`, its own sources and
  `00_shared`, in reading order with the file and line of the first
  citation). Clew checks each entry against the work its DOI names, in the
  installed offline corpora only (`SCITEX_CLEW_CITATION_RESOLVER=auto` also asks
  web services), and records the entry's file and hash. A key no longer
  cited is withdrawn. Needs scitex-clew 0.50.0; skipped with a notice without
  it or without a claim store.
- **The anchors file says where each citation mark is printed.**
  `<pdf>-anchors.json` gains `citations[<bib key>]` (`kind: "citation"`,
  `page`, `bbox`, `occurrences`), read from hyperref's `cite.<key>` link
  annotations in the compiled PDF (new dependency: `pypdf`).
- **The "Provenance marks" box counts citations on one line of their own**
  under the statuses ("K citations, M checked against their source"), worded
  by Clew (`\clewCitationSummary`); nothing is drawn with an older Clew.
- **The credit line shows Clew's short address.** After "Provenance marks
  provided by SciTeX Clew vX" the box prints `github.com/scitex-ai/scitex-clew`
  (`\clewAttributionAddress`, scitex-clew 0.50.1), so it reads on paper; the
  badge and attestation links point there too (they named the old location).
- The package icon states its source and licence (`_assets/icon.toml`); its file is
  now `_assets/icon.svg`.
- A server can compile in separate containers: `SCITEX_WRITER_COMPILE_SLOTS`
  names folders shared with worker containers. Papers, supplementary material,
  revisions and section previews are made there. Several people wait in a fair
  queue, and the editor shows the place in it, in English and Japanese. One
  person holds one place at most: a second PDF is made after the first one.
  A host names the person with `scitex_writer.compile.compiling_for`.
  A project may bring 20,000 files, 5,000 folders and 400 MB, 40 levels deep; a
  link to a folder elsewhere in the project is left out and named in the log.
  `SCITEX_WRITER_COMPILE_AT_ONCE` below the number of folders leaves spare places, so
  nobody waits until a container is back. While all of them come back the editor says
  so; every answer that names the server as the reason leaves a line in the log.

### Changed
- A new project needs no network. The template is part of the wheel, and `create-project`,
  `scitex_writer.Writer`, `ensure_workspace`, `sw.project.clone` and `update-project` copy it from there:
  the same files, links and modes a clone of the release tag gave. It always matches the engine, so
  the warnings about a missing tag and the `develop` branch are gone. Git clones a template only when
  another one is named: `--branch`, `--tag`, a template repository (`template_url`,
  `$SCITEX_WRITER_TEMPLATE_URL`), or `--git-strategy origin`.
- `sw.project.clone` and the MCP tool `writer_project_clone` make the paper only. They used to put the
  whole repository of the package into it.
- A project is made on a machine without Git, too; the log says that it has no repository.
- A new paper starts with length limits: abstract 300 words, main text 3,500 words. Being
  over them is a warning; `limits.strict: true` makes it an error. Existing papers keep
  their own `config/config_manuscript.yaml`.

### Fixed
- Highlighted, underlined, struck-out and spaced words (`\hl`, `\ul`, `\st`, `\so`) were missing
  from the PDF, without a message, with TeX Live 2025 when the lines are numbered, as they are
  in the template. They are printed again.
- **The main text cites the current numbers of the supplement.** After a table or figure was
  added there, "Table S3" stayed where the supplement said S4, and a new one was "??",
  however often one compiled: the clean-up put the numbers of the compile before back.
- **The page footer of `--signature-footer` compiles on TeX Live 2025.** It used a package
  that hyperref no longer loads, and the compile stopped.
- **Greek letters and mathematical signs typed as plain text are printed.** "ρ = −0.52"
  lost its symbol in Japanese papers (the letters α to ω, `≤`, `≥`, `≠`, `≈`) and in English
  ones (those, the minus sign `−`, raised and lowered figures, `⇒`, `∞`). In a formula,
  an English paper even printed another letter: `$5 ± 2$` read "5 ś 2". About 180
  characters are covered, in the text, the title, tables, captions, formulas and the cited
  references, in the whole paper and in the preview of a section. Copied text holds the
  character. A character that printed before is printed as before, and one that the author
  has declared keeps the author's meaning. No new system package.
- The warning for a character that is still lost says what to write instead. For a letter that no
  command writes (kanji, kana, Hangul and others) it says that no font there can show it, that the
  paper is not wrong, and whom to tell or, on the author's own computer, what to install.
- **No sign of a Japanese, Chinese or Korean paper is lost.** `①`, `☆`, `◎`, `―`, `Ⅲ` and `ⅲ` were
  missing in the PDF, also beside a few Japanese words in an English paper. Any sign that the
  Latin font lacks and the Japanese font has is printed now.
- A paper that loads `xeCJK` or `fontspec` and names no font gets one with its letters. `xeCJK`
  alone took a Chinese font, and 脳 vanished; `fontspec` alone printed no kanji. A font that the
  author has named is kept.
- The preview of a section with kanji only has the letter shapes of the whole paper, and a few
  Chinese or Japanese words among the references no longer change the font of the text.
- Every lost character is named once, for all fonts and places, however many there are. The list
  stopped after 20 lines, and one character could fill them.
- **Writer opens with the whole paper when it was made before.** It opened with a preview of
  the first section: one page with the title, the authors and "Journal Name Here", and
  Download gave that page. The menu now says whether Download gives the whole PDF or only a
  preview of the section, and the file of a preview is named so.
- The dark PDF: the "Provenance marks" box printed pale text on white. It takes the dark page's colour
  now, and the marks, the placeholder, the highlights, the revision letter's colours and boxes and the
  footer can be read as well (at least 4.5 to 1). `\hl` shows its highlight again. The light PDF is unchanged.
- The standalone editor reaches the bottom of the window; 65 px stayed empty.
- The line above the PDF that names the sections not in it is no longer half covered by the bar with
  the menu button.
- The side panel shows "Import / Export" only when it offers something. It held two notes about
  things to come.
- The standalone editor compiles the whole paper again.
- "Link to source" takes the whole number when only a part of it is selected: a double-click on
  31.9 selects "31". When the chosen value and the text differ, the dialog says what will change.
- "Link to source" tells the author when a link cannot be proven yet, in English and Japanese.
- The header of the compiled `.tex` and the signature footer name the version
  that compiled the file, found the same way as the PDF's own stamp. They read
  whatever `pyproject.toml` or `VERSION` lay beside the scripts: an old version
  in a workspace made from the template, `unknown` in an installed package (#564).
- The icons of the footer, the credit line and the badge are no longer listed as
  figures in the anchors file. A figure included through a macro is listed under
  its file, not under the macro's name (#660).
- A compile no longer needs GNU `parallel`, which no compile step uses, and the
  quick start names the commands and places that exist (#505).
- The PDF is made on a machine without GNU `parallel`. The step that makes it did not
  know the settings file there and stopped.
- The collaboration pane shows who is here on servers that keep the CSRF cookie
  from scripts: its heartbeat was refused there. When a heartbeat fails, the pane
  says so instead of staying on "Connecting…" or showing an old count.
- `scripts/build_frontend.py` removes the files of older builds. Each build left about 150
  behind, and the package shipped them. The build before the new one is kept for editors
  that are open during an update.
- `\scitexfig` and `\scitextab` in the supplement place the supplement's own figure
  or table. They read the manuscript's folder: the supplement showed the
  manuscript's figure of that number, or an old copy left there after the figure
  had moved to the supplement.
- `Writer.compile_supplementary()` builds the PDF. It passed `--figs`, which the
  script does not know: it printed its help and stopped.
- `guidelines show-methods` works: its file had a name nobody looked for.
- The check of the finished PDF also finds an unresolved claim whose id holds a
  space.
- `--help` no longer names `$SCITEX_WRITER_CONFIG`, which nothing reads, and
  gives the right default of `check-paper-symlink --level` (`warn`).
- The test of the skill pages runs; it looked in `tests/` and always skipped.

### Documentation
- The pre-submission grep gate finds what it looks for. The printed commands
  never matched `\placeholder`, `\ph` or `\hlref`, missed captions, and missed
  every claim id with a digit, a capital or a hyphen. **A manuscript that passed
  this gate before should be checked again.**
- Skill pages, usage guide, MCP reference and Sphinx quick start describe the
  commands, options, defaults and tools that exist.

## [2.59.0] - 2026-12-24

### Added

- Japanese, Chinese and Korean text is printed, in the whole paper, in the
  preview of a section, in the title, the authors, the captions and the
  references. The engine chooses by the text: a paper with such letters is made
  with XeLaTeX and a font for them, every other paper as before. A journal
  template that allows only pdfLaTeX is named before the compile, and no PDF
  without the letters is made.
- The writer looks for what a server lacks for the paper: a line above the text
  in the editor, a refusal in plain words before the compile, the same words
  from the CLI and the MCP tools, and `scitex-writer check-deps`. The declared
  system packages now include `fonts-noto-cjk`, `texlive-lang-cjk`,
  `texlive-lang-chinese` and `csv2latex`.
- The title and the authors are the first two sections of the manuscript, as
  simple fields: title, names, affiliations, corresponding author and e-mail.
  "Edit as LaTeX" shows the text of the file. Section names are in Japanese on a
  Japanese page.
- Above the PDF, one line names the sections that are not in the finished PDF
  because nothing is written there yet. A click on a name opens the place to
  write. New address `GET api/left-out`. The lists of figures and tables mark
  the template's examples.

### Changed

- The PDF holds only what the author wrote. A section is left out, with its
  heading, while it is empty or still equal to a sample text of the template,
  this release's or an earlier one's: abstract, keywords, the main sections,
  data availability, and all declarations. Above all, no paper says any more
  "The authors declare that they have no competing interests" when nobody
  wrote it. One changed word is enough to print a section. To print a sample
  text as it is, add the line `%% keep` under its heading. The words of a
  section that is left out are not counted.
- The example figures and tables of the template are not printed and take no
  number while their caption is unchanged and they have no picture or data.
- The box "Provenance marks" with the Clew badge, and the closing line of Clew,
  are printed only when the text marks something (`\vclaim`, `\sclaim`,
  `\clewval` and the like). Bars beside figures stay.
- The Clew badge counts the claims printed in the document, not all claims of the
  project: "Clew Verified" and "5 claims, 1 unverified" speak of what the reader
  sees. A printed claim that Clew does not know counts as not verified.
- A caption nobody wrote ("Replace with your figure title", "FIGURE TITLE
  HERE") is not printed. The figure has its number, and its title if it has one.
- With no citation in the text, the empty list of references is left out.
- The light beside "Compile" is yellow, not green, when the PDF lacks something:
  a letter, a reference, a number, or when LaTeX reported an error. The list
  says what is missing and where.
- An error in the text no longer costs the reference list and all numbers: the
  compile goes on after it and still reports it.

### Fixed

- When the server fails (a script without the right to run, a missing program, a
  full disk, a container that does not start), the page says that it is our
  fault and that the text is saved. It told the author to fix a LaTeX error.
- The engine runs when its files were copied without the right to execute.
- A preview with Japanese text ended in an error 500: LaTeX cuts a letter in its
  messages, and the answer could not be read.
- `compile revision --track-changes` stopped at "Unknown option", and so did
  every compile of the revision through MCP. Both are accepted now, and
  the help says that they change nothing: the letter marks its own changes.
- On a light page the findings under the text were dark on dark.
- The revision was reported as failed for one missing figure when it had none.
- The project panel shows the project's name; it showed the folder "writer". The
  line "Shared: yes" is gone, it said nothing about who can see the project.
- The button that shows the side panel has an icon again.
- The menu "More display controls" closes on a click outside and on Escape.

### Documentation

- Skill: new page on length limits (main text 3,500 words, abstract 300, supplement as
  short as sufficient) and on the per-project limits block that the build checks, for the supplement and for revisions; the
  skill's first page and the abstract page point to it.

## [2.58.0] - 2026-12-24

### Added

- The editor never silently overwrites what somebody else (a person, a program
  or the AI) changed meanwhile. If the open file changed, saving stops, the own
  text stays on the screen and is kept in the browser, and a line above the text
  offers three things: compare the two texts and put them together, keep the own
  text as a copy (`introduction (2).tex`, marked as a copy in the list of
  sections), or take the other text. If nothing was typed, the newer text is
  shown by itself, and a line says so. In English and Japanese, also on a phone.
- Text that could not be saved is kept in the browser and shown again when the
  same account opens the section the next time. Another account on the same
  browser never sees it. Kept text of another section, or of a file that is gone,
  is named when the paper is opened, with the day until which it stays: 7 days
  after that line was seen. A text nobody was told about is not removed. When a
  host does not say who is signed in, nothing is kept, and the line above the
  text says so.
- While somebody types, alone or in a shared text, the text is kept in the browser
  several times a second until the server has it. When a window ended before that,
  its words come back the next time, or are asked about; what an open window keeps
  stays with that window. A browser that cannot keep text is named above the text.
- A text counts as saved only when no save is without an answer. A word that is
  still being converted is kept as it stands, and saved once it is finished; no
  newer text is shown into it.
- `GET api/file` and the section address give the `version` of the file, and a
  save that sends it back is refused with 409 (`file_changed`) when the file has
  another one now, or with 503 (`file_busy`) when another save does not end. The
  answer to a save has the new version. A save without a version still replaces
  the file, and the server log says so once.
- `tables.add` and `figures.add` (also as MCP tools) take a `version`: what was
  changed meanwhile is not replaced, and `"none"` refuses a taken name. Their
  answer says whether something was `replaced`. `tables.list` gives the versions.

### Changed

- Needs scitex-sdk 0.5.37.
- `bib.merge` keeps entries that are only in the merged file, as the merge of
  the compile does. The editor adds papers there, and they were lost.

### Fixed

- An unknown option stops a compile with exit code 2. It printed the help and ended
  with success, so a host reported a finished compile without a PDF.
- The revision gets its PDF from the editor, the Python API and MCP again. It was
  started with an option that its script does not have.
- Several programs can add to the bibliography at the same moment. Entries were
  lost, although each program was told that its entry was added.
- The MCP tool `writer_bib_add` works again. With current FastMCP versions it
  ended in an error for every entry.
- `bib.merge` keeps an entry with an `@` in its text (a mail address) whole, and
  keys with special characters such as `+` are found.
- `figures.add` over a figure that is a link replaces the link. It wrote into the
  file of the project the link pointed at.

## [2.57.1] - 2026-12-24

### Fixed

- The heading "Tables" is printed again before the tables at the end, and a
  table placed in the text (`\scitextab`) is no longer printed a second time
  there. Joining the files to one dropped everything that stood beside an
  `\input` on its line; it is kept now, and a value read from a file in the
  middle of a sentence stays in the sentence. A second `\input` on a line is
  read, and one behind a `%` is not.
- The 3-pass engine adds up to three passes while the last one still changed the
  `.aux` file. A document that grew by a page kept the page numbers of the pass
  before: cross-references could be one page off, and the "Compiled with" line stood
  on the last page but one. If the numbers never settle, the compile says so.

## [2.57.0] - 2026-12-24

With the changes of 2.56.5, which was tagged but not published.

### Added

- An operator can turn compiling off on a server: `SCITEX_WRITER_COMPILE_OFF`.
  Every way to compile (editor, HTTP API, Python, command line, MCP tools,
  previews, diffs, arXiv export, watch mode and the shell scripts) is then
  refused before an engine starts, with the reason `turned-off` and exit code
  69. An engine script that answers with the same sentence is understood too.
- The editor shows this as a neutral notice, in English and Japanese, in the
  toolbar and in the PDF pane. It starts no compile, its compile buttons are
  disabled, and PDFs that exist are still shown and can be downloaded.

### Changed

- The compile-worker image also contains `_compile/_turned_off.py`.

### Fixed

- `scitex-writer compile content` prints its result. It ended with an
  `AttributeError` after every compile.
- The provenance diagrams are drawn again: the editor's built files contain
  Mermaid. 2.56.5 had the source change, but not the rebuilt files.
- "Download" does nothing when the PDF pane is empty. It saved an error message
  as a PDF.

## [2.56.5] - 2026-12-24

Tagged, but not published on PyPI. 2.57.0 contains these changes.

### Fixed

- No page with only the heading "Figures" or "Tables" when all of them are
  placed in the text (`\scitexfig`, `\scitextab`): the heading is printed
  with the first one that follows it.
- A footnote is not split over two pages. A link in a split footnote drew its
  frame around every line of the second page.
- Links have no coloured frames. hyperref drew them in green and red, which the
  provenance marks use for "verified" and "failed".
- The LaTeX files of the template are no longer executable.
- A compile on a busy machine no longer stops with "Missing required tools:
  pdflatex" when TeX is installed but starts slowly from its container. The
  check waits up to 120 s (`SCITEX_WRITER_TOOL_PROBE_SECONDS`), and a tool that
  gives no answer is reported as that, not as missing. The compile then ends
  with exit code 75, and `CompilationResult.worth_retrying` is true.

## [2.56.4] - 2026-12-24

Release only: the release run uses the helper files registered with the organisation's
release driver. The package is 2.56.3.

## [2.56.3] - 2026-12-24

Tagged, but not published on PyPI. 2.56.4 is the same package.

### Changed

- Needs scitex-sdk 0.5.34 (`scitex_sdk.files_below`).
- In a host, a claim's source file (`output_file`) is a file of the project.
  Another one is refused when it is registered, and a claim read from
  `claims.json` that names one is not imported; the notice says so.

### Fixed

- **The files of a manuscript are read and written inside the project**: the
  bibliography, sections, PDFs, previews, logs, claims, captions and
  thumbnails. A link that stays in the project (a project figure, the shared
  LaTeX styles) works as before, and saving through it keeps the link.
- The viewer's claim list and provenance graph (`api/claims-metadata`,
  `api/dag`) read the project's own claim store, as the claim endpoints do.
- The figures and tables panel shows an error message as text.

### Removed

- `static/writer/js/editor.js`: no page has loaded it since the editor moved to
  `static/writer/assets`.

## [2.56.2] - 2026-12-23

Tagged, but not published on PyPI. 2.56.4 contains this change.

### Fixed

- The badge of the provenance box names claims that rest on a hand-declared step
  ("451 claims, 23 declared exceptions") instead of calling them unverified. It needs the
  count from scitex-clew later than 0.68.0; with an older one nothing changes.

## [2.56.1] - 2026-12-23

### Fixed

- An application's article without a lead paragraph can be opened. The page answered with
  a server error.
- Evidence that belongs to a word shows as a chip "source", not as the claim's id.

## [2.56.0] - 2026-12-23

### Added

- A save contract for article bundles (`scitex-writer.article-bundle-save/v1`): what
  Writer sends when a user changes a bundle's text, and what the application that
  owns the bundle answers (saved, refused, conflict, forbidden).
- An application's article bundle opens on its own page in Writer (`article/`), where
  its texts can be changed and saved. Sourced numbers, tables and figures are fixed
  chips. An application registers under `scitex_writer.article_sources`.
  The page needs a host (a signed-in user); standalone Writer answers 404. It was
  tested in Chromium only.

### Changed

- The example article, the documentation and the command line help use neutral names
  for customers.

## [2.55.1] - 2026-12-23

### Fixed

- A compile that stops while preparing figures, tables or word counts says which of
  them failed and why. It said only "failed without a recognisable LaTeX error".
- The first compile of a fresh checkout no longer stores "Fig. [ref]" in the text of an
  `\sclaim` sentence, and a renumbered figure no longer keeps its old number there until
  the next compile. The stored text is brought up to date once LaTeX has run.
- `ensure_workspace(..., template_url=...)` uses that template also when the
  workspace already holds text and only the document scaffold is missing. It
  asked GitHub instead, so a host with its own copy still waited for the internet.
- The editor no longer waits for Mermaid from a CDN. Mermaid is part of the
  editor's own bundle and is loaded when the first claim graph is opened. When
  the CDN did not answer, the editor did not start.
- With the provenance marks off, the box that explains them is no longer printed.
  It described underlines and colours the PDF did not have. The Clew badge stays, in
  the same place.
- The badge, the attestation and the signature in the PDF link to the projects' current
  address, github.com/scitex-ai, instead of one that only redirects there.

## [2.55.0] - 2026-12-23

### Added

- `check-number-literals` reports numbers typed by hand into the text instead of
  cited with `\vclaim` (Python `checks.number_literals`, MCP
  `writer_checks_number_literals`, and at each compile). Off by default; set
  `number_literals.level` in `config.yaml`. Numbers that are no results are
  allowed one by one with `\noclaim`, or by kind under `number_literals.allow`.
  It does not see numbers written as words, in CSV tables or in pictures (#517).

### Fixed

- `check-overflow` reports a figure or table that is taller than its page. Its
  last lines run into the footer or off the page, and nothing said so.
- A reference added since the last build is no longer reported as missing. The
  checks read the merged bibliography but ran before the merge.

## [2.54.3] - 2026-12-23

### Fixed

- The change-tracking PDF of the supplement compiles again, with its references.
  latexdiff took a `\begin{document}` inside a preamble comment for the start of
  the document, and marked up the name inside `\ifcsname`, which guards figures
  and tables placed in the text; and BibTeX did not find a bibliography named
  with a leading `./`.
- The change-tracking PDF marks edits inside registered sentences (`\sclaim`) and
  numbers whose claim changed its value. Both were shown as if nothing had
  changed, and the old text was missing.
- A table that became too tall for its page in the change-tracking PDF, because
  old and new values stand side by side, is scaled to fit. Its last rows were cut
  off.

## [2.54.2] - 2026-12-23

### Fixed

- Provenance diagrams use Mermaid's strict mode, and error messages in the claims
  panel are always shown as text.
- A reference corrected after its check is checked again at the next compile.
  Only keys without any check were looked up, so an edited bibliography entry
  stayed marked as failed ("compile again to re-check it" did nothing).

## [2.54.1] - 2026-12-23

### Fixed

- The supplement shows the claim states of this build. `compile all` builds the
  supplement first, but only the manuscript refreshed the states, so the
  supplement showed those of the previous build: a claim that had failed since
  then still looked verified, and a new claim had no mark.
- A document without tables or figures no longer ends with a page that holds
  only the heading "Tables" or "Figures".

## [2.54.0] - 2026-12-22

### Changed

- A sentence claim (`\sclaim`) whose evidence is verified is marked in a
  neutral grey, no longer in the green of "verified": Clew checks the values
  a sentence rests on, not what the sentence concludes. The tooltip and the
  explanation of the marks say so. A sentence whose evidence is not verified
  keeps the colour of that state.

### Fixed

- Word counts no longer include the ids inside `\sclaim`, `\vclaim`,
  `\clewval` and `\clewmark`: a value counts as one word and a marked
  sentence as its own words. An abstract of 232 words was printed as 305.

## [2.53.1] - 2026-12-17

### Fixed

- The wheel carries the article example's data and figure
  (`article/examples/sample-ja/data/indicators.csv`, `figures/production.png`).
  `.gitignore` ignores `*.csv` and `*.png` everywhere and the build leaves out
  ignored files even when git tracks them, so 2.53.0's wheel lacked both; the
  release identity check stopped that publish. A test now fails when any
  tracked file under `src/scitex_writer` is ignored.

## [2.53.0] - 2026-12-17

Tagged (`v2.53.0`) but not published to PyPI: its wheel lacked the article
example files (see 2.53.1). Install 2.53.1, which carries every change below.

### Fixed

- PDF outline entries of figures and tables carry the number LaTeX prints
  (`Figure 3`, `Figure S1`, `Table 1`), read from the float counter at typeset
  time. They used the file-name prefix, so `05_throughput` printed as
  "Figure 3" was bookmarked "Figure 05", and supplementary floats lost their
  `S` prefix.
- Supplementary template: `\clearpage` before the reference list, so deferred
  figure floats are not typeset after the references and their outline entries
  no longer nest under "References".

### Added

- Articles in configurable layouts. An app hands Writer an **article bundle**
  (content: `scitex-writer.article-bundle/v1`) and Writer typesets it in a
  **layout profile** (format: `scitex-writer.layout-profile/v1` YAML --
  columns, paper, fonts, heading style, running header, full-width floats,
  caption/出典 labels, citation style). Default `paper` (Writer's normal
  format); `magazine` (Japanese A4 two columns) ships as a built-in example; a
  customer's format is a small YAML in `<project>/.scitex/writer/profiles/`
  selected by `article_profile` in that project's `.scitex/writer/config.yaml`
  (project > user `$SCITEX_DIR/writer` > package; argument > bundle > config >
  `SCITEX_WRITER_ARTICLE_PROFILE` > `paper`). Every interface takes the
  profile: Python `sw.article.render(..., profile=)`, CLI `render-article
  --profile` (+ `list-article-profiles`), MCP `writer_article_render(profile=)`
  (+ `writer_article_validate_bundle`, `writer_article_list_profiles`), web
  `POST /api/v1/writer/articles` (`profile` / `profile_spec`; queued on the
  compile pool, which now runs a job's `program: xelatex`). Outputs: PDF,
  self-contained `.tex`, `<stem>.pdf-anchors.json`, `<stem>.claims.json`
  (per-number claim markers recorded like `\vclaim`). Spec:
  `docs/06_SPEC_ARTICLE_BUNDLE.md`. New dependency: `jsonschema`.

- The compile-worker image (`scripts/containers/Dockerfile.compile-worker`)
  compiles Japanese, with both TeX programs a job may run:
  - pdfLaTeX (the default): `latex-cjk-common` (CJKutf8) and
    `latex-cjk-japanese-wadalab` (the `min`/`goth` fonts). Write
    `\usepackage{CJKutf8}` and `\begin{CJK}{UTF8}{min}...\end{CJK}`.
  - XeLaTeX (a job's `program: xelatex`, used by the article layouts):
    `texlive-xetex` and `fonts-noto-cjk` (Noto Serif/Sans CJK JP, the
    families the layout profiles name).

  A build step (`scripts/containers/compile_worker_smoke_japanese.py`)
  compiles a Japanese document with each program through the worker's own
  submit and run loop, and fails the build if either does not compile.

## [2.52.9] - 2026-12-15

### Fixed

- The compile-worker image (`scripts/containers/Dockerfile.compile-worker`)
  now holds `_compile/_confine.py` beside `_rest/_pool.py`, in the package
  layout. It copied `_pool.py` alone, so a worker started from the image's
  own entrypoint exited at import (`FileNotFoundError:
  /opt/_compile/_confine.py`); only hosts that mounted a full checkout worked.

- Every figure and table thumbnail in the Fig/Table pane was a 404 when the
  Writer was mounted under a prefix (e.g. `/apps/writer/` in the Hub): the
  list handlers returned the server's own mounted path
  (`/apps/writer/api/thumbnail?...`) and the client prepended its API base
  again (`/apps/writer/apps/writer/api/thumbnail`). `thumbnail_url` is now an
  app-relative endpoint (`api/thumbnail?kind=...&path=...`) that the client
  resolves with `resourceUrl`, the same helper every other Writer call uses
  (it adds the mount and the project selector). `resourceUrl` now refuses a
  site-absolute path instead of stacking the mount onto it. Standalone at `/`
  is unchanged.

## [2.52.8] - 2026-12-15

### Fixed

- The citation-trust check (and the `citation-verification.json` it feeds)
  reported a real, DOI-resolved citation as a "weak title match" whenever
  its bib title had a braced group: `title = {... intracranial {EEG}, ...}`
  scored 0.715 against the registry's title (threshold 0.8). The check's
  bib reader took a field value with a non-greedy `{(.*?)}` and so stopped
  at the first inner `}` (`... intracranial {EEG`); accented authors
  (`Carre{\~n}o`) were cut the same way, and bare values (`year = 2020`)
  and `#` concatenations were dropped. Values are now read by brace
  balancing, whole, in every form.
- The trust check scores titles with scitex-clew's `title_similarity`, the
  normaliser clew's own citation check uses (LaTeX commands, accents, math
  mode, HTML, NFKC, diacritics, dashes, omitted subtitles), so the two
  checks can no longer disagree on the same title. Requires scitex-clew
  0.59.0 and scitex-scholar 1.30.0 or newer (`[all]`).

## [2.52.7] - 2026-12-15

### Fixed

- The compile's bibliography merge (`merge_bibliographies.py --include-output`, where `bibliography.bib` is both input and output) never settled when a work was present under two cite keys, e.g. a preprint (`10_31234_osf_io_jks2u`) and its published version (`10_3758_s13428-020-01436-x`): one merge added the preprint key, the next dropped it, so every compile rewrote a committed `bibliography.bib`. A duplicate's metadata merge applied "longer value wins" to the cite key too, silently renaming the stored entry while the key index still named the old key. A merge now never changes a stored entry's cite key (only the cited-spelling rule for one key in two spellings does), so both keys survive and `merge(merge(x)) == merge(x)`. When a real entry replaces a stub under a different key, the stub's key is kept as well instead of being lost.

## [2.52.6] - 2026-12-15

### Changed

- A reference verified by hand (bib field `manually_verified`, no DOI or other identifier) is written to `<pdf>-citation-verification.json` as a declared exception (`"status": "exception"`, `"match": "manual"`, the author's note as the reason), not as verified: only a lookup verifies, and a hand-written note uses the same exception mechanism as scitex-clew. An entry with an identifier is always looked up; the note is ignored there. Requires scitex-live-paper with the `exception` citation status.

## [2.52.5] - 2026-12-14

### Fixed

- A reference the author verified by hand (bib field `manually_verified`, e.g. proceedings without a DOI) was written to `<pdf>-citation-verification.json` as `stub` when no metadata source listed it, so Live Paper counted it as unverified. It is now `"status": "verified"`, `"match": "manual"`, with the author's note as the reason (requires scitex-live-paper with the `manual` match).

## [2.52.4] - 2026-12-14

### Fixed

- A fresh claim store (new clone, emptied store) imported figure, table, citation and sentence claims from the derived `00_shared/claims.json`, with the hashes of the last build. A figure that had changed since kept its old hash and showed as suspect even after the compile re-registered it, until the generated file was deleted by hand. These re-derived types are no longer imported from a derived export (the compile re-registers them from the current sources), and the sync says so. Value and statistic claims are imported as before. The import rules moved to `_claim_import.py`.

## [2.52.3] - 2026-12-14

### Fixed

- An outdated project copy of a writer-managed style file printed wrong numbers without any error. A project's `00_shared/latex_styles/` is copied from the template when the project is created, and `pip install -U scitex-writer` does not refresh it. A project vendored before the 2.52.2 fix of `\clewval` inside `\sclaim` therefore kept the old `clew_presentation.tex` and printed, for example, "AUC rose from 0.74 to 0.74" for 0.68 -> 0.77. The writer-managed files (`clew_presentation.tex`, `noclaim.tex`, `sclaim.tex`) now ship with the engine. When the project's copy differs from the installed one, the compile uses the installed version and warns, naming the file and `scitex-writer update-project --yes`. The project copy is not edited, and author style files (fonts, columns, bibliography) still compile as written. `10_compilation.md` said compiles ignore project copies, which was true only for the engine; it now says which style files are the project's and which are writer-managed.
- One compile is enough for a sentence that rests on a figure. Figure claims were registered only after the PDF existed (they need its anchors file), i.e. after the pre-compile step had registered the `\sclaim` sentences. The first compile after adding an `\sclaim` resting on a figure therefore showed SUPPORT_MISSING, and only the second compile was correct. The pre-compile step now registers the claims a sentence rests on first: figure claims from the caption files (`register_figure_claims.py --from-sources`, same ids and documents as after the PDF, never withdrawing), then citation claims, and only then the sentences. Value and statistic claims are already registered by the author's runs.
- A sentence claim's stored text (`claim_value`) was its escaped LaTeX, e.g. `Clew reported \textbackslash{}vclaim{e3\_reached\_correct} claims (Fig.~\textbackslash{}ref{fig:e3\_faults}B)`, and that is what the Live Paper claim pane showed. It is now the sentence as the PDF shows it. Each `\vclaim`/`\clewval` becomes its claim's value. `\ref` becomes the printed label from the last compile's `.aux`, or `[ref]` before the first compile. `\cite` becomes its printed label, or `[<key>]`. Escapes and formatting become plain characters. The LaTeX is kept as `value["latex"]`. The claim declares `claim_value_format: plain` so that scitex-clew escapes it when it writes TeX.
- Requires scitex-clew >= 0.56.2, which escapes a plain-text claim value (`claim_value_format: plain`) when it writes `clew_rendered.tex`.
- Citation claims were registered for keys that are not citations: the scan read the style files under `<doc>/contents/latex_styles/` (where `\NewDocumentCommand \clewcite { m } { ... \cite {#1} ... }` defines the citation macro) and registered `m` and `#1` as cited keys, which a reader's Citations tab then listed as missing references. Style files are no longer searched, and a macro parameter (`#1`) is never a cite key. The same holds for every scan of the sources (sentence claims and claim call sites too): one walker reads the manuscript, supplementary and revision contents and leaves out every `latex_styles` directory, copy or symbolic link, in a plain project or a writer workspace nested in one (`.scitex/writer/03_revision/contents/latex_styles/` was the case found). `check_cited_states.py` drops macro parameters as well.

## [2.52.2] - 2026-12-13

### Added

- Statistic claims accept a `template` / `template_<style>` like value claims, so a test the field set does not name (Brunner-Munzel, Mann-Whitney, Wilcoxon, ...) and an effect size other than `d` / `eta2` (Cliff's delta, odds ratio, ...) print as the author writes them, e.g. `{"W": 6.98, "p": 5.2e-11, "delta": 0.457, "template": "$W = {W:.2f}$, $p {p_fmt}$, $\\delta = {delta:.2f}$"}`. The template sees the claim's fields plus `p_fmt`, the p-value as the style prints it (`< 0.001`, `= 0.042`). Without a template, or when it names a missing field, the rendering is unchanged.
- A statistic claim can carry its effect size as an odds ratio: `odds_ratio` in the claim value is typeset after the p-value as `$\mathrm{OR} = x.xx$` (`OR = x.xx` in the plain style), like Cohen's d and eta squared. This is the effect size scitex-stats reports for McNemar's test (`test_mcnemar(...)["odds_ratio"]`), so a paired comparison of two classifiers is printed as χ²(df), p and OR from one located claim.
- Every key the manuscript cites is a Clew citation claim, not only the keys cited inside an `\sclaim`. Before each compile, `register_sentence_claims.py` registers a citation claim (bib entry + DOI resolution record, checked against the record the DOI resolves to) for each `\cite` / `\citep` / `\citet` key in the contents that has none, located at its first citation; commented-out citations are ignored. A reader's Citations tab then lists every reference with its state, as scitex-clew's citation-claims documentation describes.

### Fixed

- A `\clewval` inside an `\sclaim` (or `\clewmark`) sentence printed the WRONG NUMBER when the provenance marks were on: the sentence's wavy underline (ulem) typesets its text word by word, and the nested `\clewval` inside it printed the value of the last `\clewval` typeset before the sentence (or `[clew: id ?]`), with no error. `\clewmark` now replaces each nested `\clewval{id}` by that claim's registered value before the sentence is underlined; the value carries the sentence's underline. Found in a technical report whose Discussion sentences quote their numbers: every quoted value printed as the same number.

- The bibliography merge dropped a cited key. A project citing `wilkinson2016fair` (its `references.bib`) next to the writer's example `bibliography.bib`, which holds `Wilkinson2016FAIR`, got the example's spelling only, so `\cite{wilkinson2016fair}` was undefined and the reference vanished from the PDF (citation verdict `not_in_bib`). Cite keys are now compared as BibTeX compares them (ignoring case; BibTeX drops a second spelling as a "Repeated entry"), and when two spellings of one key meet, the spelling the manuscript cites is kept. The same work (DOI, or title and year) under a genuinely different key keeps that key too, with the merged metadata (`cite_keys_kept` in the merge statistics), instead of being folded into the first key. The entry-matching code moved to `scripts/python/_bib_dedup.py` (re-exported by `merge_bibliographies.py`).

## [2.52.1] - 2026-12-13

### Fixed

- The 2.52.0 release's test leaf failed in `test_sclaim_supports.py` with "No module named 'scitex_clew'": the test replaced `PYTHONPATH` for the engine scripts it runs, and the release driver supplies the dependencies through `PYTHONPATH` (a `--target` install). The test now prepends the source tree to the inherited `PYTHONPATH`. No change to the package itself; 2.52.0 was tagged but never published, so 2.52.1 is the first release on PyPI with the 2.52.0 changes below (`\sclaim`, claim supports).

## [2.52.0] - 2026-12-13

### Added

- Sentence claims that rest on evidence (scitex-clew 0.56 claim supports). `\sclaim{<id>}{<id1>,<id2>,...}{<sentence>}` prints the sentence unchanged and, before every compile, registers it as a sentence claim (a Clew text claim) whose supports are the listed entries plus every `\vclaim{x}` / `\clewval{x}` and every `\cite{k}` (as `cite:k`) inside the sentence, de-duplicated; its location is the `\sclaim` call, recorded in the `.aux` like `\vclaim`'s. Clew verifies the sentence through its supports: when one fails, the sentence shows that state in the provenance marks, and its tooltip names the failing upstream (`SUPPORT_FAILED: robust -> acc (HASH_MISMATCH)`, from the generated `00_shared/sclaims_rendered.tex`). A cited key with no citation claim gets one; sentence claims whose `\sclaim` was removed are withdrawn. A new pre-compile lint (`check_sentence_claims.py`, level `sentence_claims`, default `error`) fails an `\sclaim` that rests on nothing after the automatic additions. A project whose styles predate `\sclaim` gets the engine's definition injected (`scripts/tex/sclaim.tex`, byte-identical to the template's, as for `\noclaim`).
- `sw.claim.add(..., supports=[...])`, `writer_claim_add(..., supports=[...])` (and `writer_claim_add_many`), and the new CLI `scitex-writer claims add <id> <type> <value-json> --supports a,cite:k,file:p` / `claims list` pass claim ids, `cite:<key>` and `file:<path>` entries to `scitex_clew.add_claim(supports=...)` unchanged; `get`/`list` return each claim's supports.

### Changed

- scitex-clew floor 0.56.0 (claim supports).
- `\clewval` / `\clewmark` keep their position-mark number per claim id, so a sentence holding a value claim records both claims' start and end marks.

## [2.51.20] - 2026-12-13

### Fixed

- The hub's Compile button (and every other full compile and section preview) failed with `! Undefined control sequence … \noclaim{1-min}` in a project whose `00_shared/latex_styles` was vendored before 2.51.15. A project's styles are copied from the template at creation and refreshed only by `scitex-writer update-project`, so a macro the engine introduced later was missing although the installed writer expects it. The engine now injects its own definition of each writer macro the document's preamble lacks (`scripts/python/_engine_macros.py`, currently `\noclaim` and `noclaimblock`), just before `\begin{document}`, in the full-compile flattener and in the section preview; a project whose styles define it compiles exactly as before. The definition is the template's `00_shared/latex_styles/noclaim.tex`; the engine keeps a byte-identical copy in `scripts/tex/` (shipped with the package; a test keeps the two equal). The minimal preview wrapper also gets a `\clewval` placeholder. Test: a project with pre-2.51.15 styles whose abstract uses `\noclaim` and `\clewval` compiles through `compile.sh` (before: `Undefined control sequence`, exit 3) and previews.

- The hub Writer's single-section preview failed with `! Undefined control sequence` on the first writer macro a section used (for example `\noclaim{1-min}` in the abstract): it wrapped the section in a bare article preamble, and the writer's macros live in the project's `00_shared/latex_styles`, which only a full compile loaded. A section now previews in the preamble a full compile of its document uses: `<doc>/base.tex` up to `\begin{document}`, with every `\input` inlined from the project by the full compile's own flattener (`scripts/python/_project_preamble.py`), so `\noclaim`, `\clewval`, `\vclaim` and the rest are defined exactly as in the PDF. The TeX run stays confined to its private directory. A front-matter section (abstract, keywords, highlights) is placed inside `frontmatter` when the class defines one, because elsarticle prints those only at `\end{frontmatter}`. `compile.content()` takes `document=` (`01_manuscript` by default); the hub derives it from the section path, and its preview cache key now covers `base.tex` and the shared style files. A project without a `base.tex` keeps the previous minimal preamble. Test: an abstract using `\noclaim` and `\clewval` previews in a real TeX run and shows "Sessions lasted 1-min".

## [2.51.19] - 2026-12-12

### Fixed

- `make compile` stamped the PDF with a stale writer version (for example "SciTeX Writer v2.51.15" on a PDF built by 2.51.18), and the project's engine-drift check failed until `scitex-writer update-project -y` was run. The shell engine (`compile_manuscript.sh` / `compile_supplementary.sh` / `compile_revision.sh`, which `make compile` runs) never rewrote `00_shared/scitex_writer_version.tex`; only the Python/CLI/MCP path did. Every path now writes the stamp through one function, `write_version_stamp` (the shell engine via `scripts/python/stamp_version.py`, before LaTeX runs; it stops the compile if the stamp cannot be written). Test: a real shell compile of a workspace with a stale stamp leaves the stamp file and the PDF Creator naming the installed version.

## [2.51.18] - 2026-12-12

### Fixed

- `\noclaim` regions inside a table fitted to the line width (`\resizebox`) were recorded where the unscaled table would put them, so a Live Paper coverage check saw the marked text (patient labels, for instance) outside its region and could flag it as unregistered. The scaled-box record now also carries the range of `\noclaim` regions typeset inside it (`\v@noclaimscale`; `\noclaim` numbers its regions on its own counter), and `emit_claim_anchors.py` maps those regions into the scaled box as it already does for claim marks. Test: each region in a scaled table holds exactly its label (before: `"A header\nRow 1 w"`, `"Row 2 w\nRow 3 w"`).

## [2.51.17] - 2026-12-12

### Added

- `sw.claim.add_many(project_dir, claims)` and the MCP tool `writer_claim_add_many` register a list of claims at once: one store sync before and after, one scan of the manuscript for call sites, and one clew export (`scitex_clew.claims_batch`). A claim that is refused (e.g. its value disagrees with its source) is listed under `failed`; the others are still registered. Progress (count, rate, ETA) is logged at INFO every 100 claims.

### Fixed

- Claim boxes of values in a table fitted to the line width (`\resizebox`, which every generated table uses) were misplaced in `<pdf>-anchors.json`: shifted up and right of their cells, a whole column in the right margin. `\pdfsavepos` ignores the scaling, so each mark was recorded where the unscaled table would have put it. The recorder now notes every `\resizebox` / `\scalebox` (reference point, scale, the marks typeset inside) and `emit_claim_anchors.py` maps those marks into the scaled box. Regression test compiles a scaled table with `\clewval` in several columns and checks each box holds exactly its cell value.
- `scitex-writer compile-manuscript` reported a FAILED compile for a manuscript with about 900 claims although its PDF had been written: the run hit the fixed 300 s timeout in the claim steps that follow the PDF. The default timeout now grows with the registered claims (300 s + 0.5 s per claim, read from `00_shared/claims.json`), `compile-manuscript` / `compile-supplementary` / `compile-revision` take `--timeout`, and a run that times out after writing its PDF (newer than the run's start) is a success with a warning naming the incomplete steps. The dominant claim-step cost, Clew re-reading its provenance-gap ledger once per claim while re-verifying every claim (29 of 34 s for 900 claims), is fixed in scitex-clew 0.54.1 (4.4 s).
- On the first compile after a figure was redrawn, its claim bar came out red and only the next compile showed it green: the provenance marks (`clew export-tex`) were written before the figure claim was registered again (that happens after the PDF exists, from its anchors file), so they verified the claim of the old image. The compile now refreshes the existing figure claims against the current images (`register_figure_claims.py --refresh`) just before the marks are written.
- A figure whose bold caption title holds a braced macro (`\textbf{Title with \noclaim{1} inside.}`, `\clewval{...}`) no longer aborts the compile with "File ended while scanning use of \pdfbookmark". The Python figure pipeline cut the bookmark title at the first `}`; it now uses the brace-balanced `caption_title()` that tables and the shell pipeline already use, which drops the macro names and keeps their arguments.
- Registering claims one by one slowed down as the manuscript grew: each `sw.claim.add` read the whole claim scope from the store six times and resolved every stored claim's paths twice. It now reads the scope once per sync and resolves the project's path roots once per read. With scitex-clew >= 0.54.0 the clew side of each add no longer grows with the store either.

## [2.51.16] - 2026-12-12

### Fixed

- The read-only viewer page now mounts the shared SciTeX app header (title, version, project picker) as its top row, like the editor. The SDK app-header rule requires it on every app page (#663).

## [2.51.15] - 2026-12-12

### Added

- `\noclaim{...}` and the `noclaimblock` environment mark text the author declares is not a result (a level name, a postcode, a quoted literature statistic). They change nothing on the page. Their positions go to `<pdf>.pdf-anchors.json` as `noclaim` regions, and the Live Paper coverage check does not flag anything inside them.
- The writer marks its own non-result text the same way: every count the word-count line prints, the `wordcount` environment, and the elsarticle author/affiliation block.

## [2.51.14] - 2026-12-11

### Added

- Manuscripts can opt into XeLaTeX through `latexmk`.

### Fixed

- The shared Rich PDF preview starts in text-selection mode. Drawing a rectangle requires choosing an annotation tool.

## [2.51.13] - 2026-12-09

### Fixed

- Writer checks whether its standalone server is alive on Windows without stopping it. After the server exits, the next status check removes the stale state so Writer can start again.

## [2.51.11] - 2026-12-07

### Added

- **A figure claim is marked by a bar on its left.** When Clew's markers are
  on, a figure whose label (or image file stem) names a Clew claim gets a
  thin vertical bar in the claim's status colour, 1.5 mm left of the text
  column and as tall as the graphic, instead of no mark at all (a frame
  around a figure reads as clumsy). It sits between the line numbers and
  the text, in the column the figure is in; the figure itself carries the
  claim's tooltip and its `clew-<id>` destination. A preamble can move it
  (`\newdimen\clewfigbarsep \clewfigbarsep=6mm` puts it in the line-number
  column) or change its weight (`\clewfigbarwidth`, default 0.8pt). The
  figure recorder draws it from the previous pass's positions, so the
  graphic's box and its anchor are unchanged.
- **`bar_x` in the anchors file.** Every placed figure, and its anchor,
  records where the bar is drawn (the x of its centre line, PDF points), so
  a reader such as scitex-live-paper draws its own bar on the PDF's.

### Changed

- **develop carries the released version.** Releases bumped `pyproject.toml`
  only on the branch merged into `main`, so develop still said 2.45.3 at
  2.51.10 and editable installs reported that version. `main` is merged back
  into develop after each release, and a new check
  (`version-not-behind-tags`, `scripts/ci/check_version_not_behind_tags.py`)
  fails when develop's version is older than the newest `vX.Y.Z` tag.

## [2.51.10] - 2026-12-07

### Fixed

- **The Provenance marks box appears with the default git strategy.** A
  `create-project` workspace (`<project>/.scitex/writer`) is its own git
  repository under the default `child` strategy, so Clew, run inside it, saw
  none of the claims registered at `<project>`: the badge counted 0 and no
  box was drawn. The compile now resolves Clew's project from `<project>`
  (Clew's own rule, the one the claim handlers already used) and exports it
  as `SCITEX_SESSION_PROJECT_ROOT`, so every Clew step of a compile sees the
  same project under `child`, `parent` and `none`.
- **Compiling outside git works and fails loudly where git is needed.** With
  `--git-strategy none` the compile exited 128 with no message after "Engine
  Selection": every engine script captured `git rev-parse --show-toplevel`
  under `set -e`. A missing repository now falls back to the project
  directory; restoring a snapshot (git tags) says that it needs git. A test
  rejects any engine script that captures git output without a fallback.
- **`update-project` works from the project root.** It used to answer
  "00_shared/ directory not found"; it now uses `<project>/.scitex/writer`.
- **The compile uses the installed Clew.** It ran the first `clew` on PATH,
  which could be another version than the one installed with Writer (and
  stamped that version on the attribution line). It now runs the `clew`
  beside Writer's own interpreter; `SCITEX_WRITER_CLEW_BIN` still overrides.
- **New projects get the template of the installed release.**
  `create-project` and `update-project` cloned the template's `develop`
  branch. They now clone the tag `v{version}` of the installed Writer;
  `develop` only for a development install, or a template without that tag,
  with a warning. `--tag` and `--branch` still override.
- The badge reads "1 claim", not "1 claims".

## [2.51.9] - 2026-12-07

### Fixed

- **A redrawn figure keeps one figure claim.** figrecipe gives every save a
  fresh random figure id, and the compile registered each figure claim under
  it, so every redraw left the previous claim behind. Figure claims are now
  keyed by the figure's LaTeX label (else its source image's project-relative
  path), and each compile withdraws the figure claims it registered for that
  document that are no longer current, including ones an older version
  registered under a random id. Claims registered by other tools, and other
  documents' figure claims, are never touched.

## [2.51.8] - 2026-12-07

### Added

- **Brand marks on the provenance lines.** The "Compiled with SciTeX Writer"
  footer now starts with the Writer icon of the SciTeX package icon set (Font
  Awesome Free "file-pen", CC BY 4.0; licence shipped as
  `scitex_writer/_assets/FONT_AWESOME_FREE_LICENSE.txt`), and the Provenance
  marks box's attribution line with Clew's icon (when scitex-clew 0.49 or
  later places it beside `clew_rendered.tex`). Both are vector PDFs at text
  height, in SciTeX navy. Writer's PDF is shipped in the package
  (`scitex_writer/_assets/`, converted once from the SVG, checked by a test)
  and copied to `00_shared/` with the version stamp; nothing is converted or
  fetched at compile time. When a file is missing the line is drawn without
  its mark.

## [2.51.7] - 2026-12-07

### Added

- **Sentence claims and chi-square statistics.** `claim_type="sentence"`
  registers a key sentence whose numbers are filled from data
  (`{"template": "... {svc:.4f} ...", "svc": 0.9612}`; give `source_keys` so
  Clew checks each number against its source). It is stored as Clew's `text`
  claim, the kind the Live Paper lists under "Sentences". A `statistic` claim
  now formats a chi-square test, `{"chi2": 553.8, "df": 1, "p": ...}` ->
  `$\chi^2(1) = 553.80$, $p < 0.001$`.

### Fixed

- **The PDF's word-count line says "1 figure", not "1 figures".** The 2.51.4
  fix reached only the terminal summary; the line in the PDF comes from the
  project's own `contents/wordcount.tex`, whose nouns were literal text. It now
  uses `\readwordcountnoun{<file>}{figure}{figures}` and
  `\scitextabletotalnoun{table}{tables}` (new in `formatting.tex`), singular
  for a count of exactly 1. `update-project` gives existing projects the new
  `wordcount.tex` when theirs is byte-identical to a default an earlier release
  shipped (backed up first; an edited file is the author's and stays), and
  syncs the new macros with the other style files.
- **A claim's wavy underline stays under the claim.** ulem's `\uwave` widened
  each underlined stretch by half a wave period on both sides and laid the
  wave on page-aligned leaders, so under "687" the wave started late and ran
  about 2pt past the last digit, as if it underlined the following space.
  Marks, the box's status labels and marked citations now use `\clewUwave`
  (centred leaders, no widening); a compile test measures the wave against
  each value's glyph box.

## [2.51.6] - 2026-12-07

### Added

- **The "Provenance marks" box ends with Clew's attribution line.** One small
  grey line at the foot of the box, "Provenance marks provided by SciTeX Clew
  vX.Y.Z", linked to Clew's project page. Clew supplies the text and the link
  (`\clewAttributionText` / `\clewAttributionURL` in `clew_rendered.tex`,
  scitex-clew 0.47 and later); Writer only draws them. With an older Clew no
  line is drawn and nothing is warned. The box grows by about one small line;
  the demo manuscript's first page keeps its footnote.

## [2.51.5] - 2026-12-07

### Fixed

- **`\clewval` claims are boxed in the Live Paper.** Only `\vclaim` wrote its
  position to the `.aux`, so a manuscript written with `\clewval` (the
  provenance-marked value) had marks in the PDF but no claim box in
  `<pdf>-anchors.json`, and the Live Paper could not frame or open any of its
  values. `\clewval` and `\clewmark` now record their start and end exactly
  like `\vclaim`. The claim locator, the undefined-claim gate and the
  completeness check read `\clewval{id}` as a use of the claim too.
- **One figure, one figure claim.** The compile registered a figure claim
  under figrecipe's figure id even when the author had already registered the
  same image under their own id, and Clew's Live Paper bundle export then
  refused both ("two figure claims share figure_id"). An image that already
  has a figure claim now gets no second one; that claim receives the figure's
  box in the anchors file, and a duplicate an earlier compile registered is
  withdrawn.

## [2.51.4] - 2026-12-07

### Added

- **One command applies a release's CI-built offline docs patch.**
  `python scripts/apply_docs_review_patch.py --pr <n>` waits for the pull
  request's `vendor` run, downloads its artifact, refuses a patch built for
  another commit, one that does not match its manifest's SHA-256 or one that
  touches files outside `src/scitex_writer/_sphinx_html`, prints any change
  beyond the version string, and commits the patch (`--dry-run` to inspect).
  The workflow itself stays read-only. See `docs/DOCS_REVIEW.md`.

### Fixed

- **"1 figure", not "1 figures".** The compile's word-count line (and the
  "N figures/tables compiled" lines) take the singular for a count of
  exactly 1: "1 figure, 1 table, 1 word for abstract"; other counts keep
  the plural.
- **A figure without a figrecipe recipe gets its figure claim too.** Only
  figures whose figrecipe recipe sat beside the image were registered, so a
  figure that a recorded run saved some other way (`stx.io.save` of a
  composed or cropped image) was never framed in the Live Paper. The anchors
  file now names such a figure's `source_image` (the real file behind the
  linked copy), and the compile registers a figure claim under its id (the
  file stem) when Clew knows the run that wrote those bytes; otherwise no
  claim is kept, as before. A figure id that already names a claim of
  another type is left alone.
- **The plural test runs where `yq` is missing.** It sourced the whole
  `count_words.sh`, which loads the YAML config and exits without `yq`;
  the summary code now lives in `count_words_display.src`, which the
  test sources alone.

## [2.51.3] - 2026-12-07

Tagged, not published: its release tests failed in the release image,
which has no `yq` (see 2.51.4). Its fixes ship in 2.51.4.

## [2.51.2] - 2026-12-07

### Fixed

- **A fresh store no longer gets stuck on a claim whose data changed.** In a
  fresh clone (or any empty store) the first sync imports every claim from the
  committed `claims.json`. A claim whose source now says something else (the
  pipeline was re-run) raised and aborted the whole sync, and since every
  `writer_claim_add` syncs first, the new value could not be registered
  either. Such a claim is now held, not imported, with a warning naming it;
  the other claims import as before, and the author registers the current
  value normally. The location and hash helpers moved to
  `_claim_locate.py` (re-exported, no API change).

## [2.51.1] - 2026-12-07

### Changed

- **scitex-clew floor raised to 0.46.0** (`[all]` and `[dev]`), the first Clew
  that writes the status wording the "Provenance marks" box prints
  (`\clew@meaning@<status>`). 2.51.0 named 0.45; that version went to another
  Clew release.

## [2.51.0] - 2026-12-07

### Added

- **Live Paper figure frames: figure anchors keyed by figrecipe's figure id,
  and figure claims linked to their producing run.** The flattener injects a
  recorder around graphics' `\Ginclude@graphics` (every workspace, whatever
  its template), so each included graphic writes its page and box to the
  `.aux`. `<pdf>-anchors.json` now carries `figures[<figure id>]` (page, box,
  included image, figrecipe source image and recipe, LaTeX label), keyed by
  the `id` figrecipe records beside every saved figure (else the image stem),
  and the same box in `anchors[<figure id>]` with `kind: "figure"`. After the
  anchors, `register_figure_claims.py` registers a Clew figure claim under that
  id (`\ref{<label>}`, located at the caption's `\label`) for each figure saved
  inside a Clew session, and keeps it only when Clew resolves the run that
  produced the image. The Live Paper viewer then frames the figure and opens
  its evidence; before, no figure was ever framed.
- **Live Paper citation verdicts: `<pdf>-citation-verification.json`.** After
  every compile, the keys the compiled document cites are verified with
  scitex-scholar (the citation-trust check's verifier and verdict cache) and
  written in scitex-live-paper's `citation-verification/v1` contract: a
  resolved DOI is `verified`/`doi`, a title-only match `unverified`/`metadata`,
  an identifier that did not resolve `unverified`/`unresolved`, a reference no
  source has `stub`/`not_found`. When no check can run (scholar missing, no
  bibliography, `citation_trust.level: off`, offline lookups), the file still
  says so: `checker.state: "unchecked"` with the reason and every citation
  `unknown`. scitex-clew's bundle export carries it as
  `citation-verification.json`; before, every citation showed "not yet
  confirmed". The citation-trust cache now also keeps the resolved DOI and
  resolver.

### Changed

- **The "Provenance marks" box takes each status's meaning from Clew.** The
  four lines (verified / suspect / failed / exception) were Writer's own text
  and disagreed with the Live Paper Key; they now print Clew's wording
  (`\clew@meaning@<status>` from `clew export-tex`, scitex-clew 0.46 and
  later), the same text the Key shows. With an older Clew the labels stand
  alone and the compile warns; Writer does not invent the meaning.

### Fixed

- **No cyan link box around the claims badge or the claim marks.** Clew's own
  links (badge, attestation line, signature, every claim mark) now draw no
  hyperref border. The setting is scoped to those links: the document's other
  links keep their border, `hidelinks` or `colorlinks` choice.

## [2.50.0] - 2026-12-07

### Added

- **Provenance marks are on by default in new projects, with Clew's own
  wording.** `create-project` writes a workspace `config.yaml` with
  `clew_presentation: on` (existing projects keep their setting), and
  `render_clew_toggles` now also reads the workspace `config.yaml`. The compile
  pipeline asks scitex-clew to write `00_shared/clew_rendered.tex` itself
  (`clew export-tex`, scitex-clew >= 0.44: re-verify, then palette, counts,
  per-claim data and the explanation `\clewExplainerBody`), so the
  "Provenance marks" box shows Clew's explanation instead of "Provenance
  wording pending". With an older clew the previous JSON-to-TeX path runs and
  says to upgrade; clew's own error lines are shown when an export fails
  (they were discarded). The box, badge and attestation are shown only when
  there are claims, so a project without any gets no empty box; with the box
  on, the badge sits in its heading line (placed before the front matter it
  filled page 1 on its own). New skill
  leaf `19_provenance-marks.md`: how to turn the marks on/off and what each
  colour means.

### Fixed

- **Provenance marks with a source link compile on TeX Live 2021.**
  `clew_presentation.tex` used `\tl_put_right:Nv`, which the l3kernel in the
  writer's texlive.sif does not define: every `\clewval` whose claim had a
  source link stopped the compile with "Undefined control sequence". It is now
  `\exp_args:NNv \tl_put_right:Nn` (same expansion), covered by a compile test
  that runs in that image.

## [2.49.20] - 2026-12-07

### Fixed

Found by creating and compiling a real paper with scitex-writer (#605):

- **A new project gets its own `.gitignore` and version stamp.** The workspace
  inherited the package repository's developer ignore list (`**/*.png`,
  `**/*.csv`, `**/*.pdf`, `*old*`, ...), so the figure and table media the
  compile gates require stayed untracked; and `00_shared/scitex_writer_version.tex`
  said 2.13.4 until the first compile. `create-project` now writes a workspace
  `.gitignore` that ignores only generated files, and stamps the installed version.
- **The citation gates read the manuscript sources, not a stale build.** Before
  a compile, `manuscript.tex` is the previous build (in a new project: the
  template's), so the gates checked the template's citations. The compiled
  document is used only while no source is newer, and is never scanned as a source.
- **The bibliography works with bibtexparser 1.x and 2.x.** The merge script
  imported 1.x modules, reported any ImportError as "bibtexparser not installed",
  and the stage still showed a check mark while the manuscript compiled against an
  empty bib. Bib I/O now goes through one adapter for both versions; a failed merge
  fails the stage and leaves `bibliography.bib` unchanged. The citation-trust check
  hands scitex-scholar the entries it parsed itself (scholar's own parse needed 1.x
  and dropped every `@misc` on 2.x).
- **Engine Python steps run under the interpreter scitex-writer is installed in**
  (`SCITEX_WRITER_PYTHON` defaults to it), not the first `python3` on PATH.
- **A caption title with a command no longer stops LaTeX.** The bookmark title was
  cut at the first `}` (`\textbf{... (\texttt{node\_q}).}`), leaving
  `\pdfbookmark` unbalanced ("Runaway argument", no PDF). Titles are now read by
  brace balancing and written as plain text.
- **Figure JPEGs no longer fail the media gate on the next compile.** PNG-derived
  JPEGs are written to `jpg_for_compilation/` instead of beside their source, and
  authored JPEGs are linked there by a relative link (an absolute host path does
  not resolve inside the TeX container or in another clone).
- **The template bibliography holds real references** (CrossRef-verified DOIs)
  instead of invented `10.1234/...` DOIs.
- **`update-project` removes the vendored engine even when the installed writer
  is behind PyPI.** The outdated-source refusal ran first, so a 2.45-era project
  kept its `scripts/` and `./compile.sh` went on running the old bibliography
  merge. Removing stale engine copies needs no template, so it now happens
  before the refusal, and the message says to compile with
  `scitex-writer compile-manuscript -p <project>`.
  It also runs before the git-safety refusal, so uncommitted author edits
  elsewhere no longer keep a stale engine in place. Only provably recoverable
  files are removed at that point: byte-identical copies of the installed
  engine, and (in a git workspace) files git tracks unmodified. An untracked or
  edited file under `scripts/`, or any non-identical file in a workspace without
  git, is kept and listed (`engine_kept`).
- **The merged `bibliography.bib` is written as `field = {value}` throughout.**
  One-time textual churn on the first compile after upgrading from a release that
  wrote it with bibtexparser 1.x's `BibTexWriter`; the entries are unchanged.
- **A `\paragraph` no longer stops an elsarticle manuscript.** titlesec cannot
  read elsarticle's `\paragraph`/`\subparagraph`, so the first one raised "No
  format for this command"; latexmk then never ran bibtex (no `.bbl`, every
  citation undefined, front-matter table count wrong). The template's
  `packages.tex` now gives both an explicit run-in format.
- **A failed compile says why.** The result, the event log and the CLI now carry
  the first LaTeX errors (with file:line) and the engine's `ERRO`/`[FAIL]` lines,
  plus the log path, instead of `errors: null`.
- **A failing claim store says how to proceed** (repair it, or build without claim
  values via `SCITEX_WRITER_CLAIMS_STORE=unavailable`).

## [2.49.19] - 2026-12-06

### Fixed

- **An empty compilation log no longer covers the editor.** Before the first
  compile, opening the log panel took almost half the screen (up to 45% of the
  window height) to show nothing. The panel now shrinks to one line, "No
  compilation log is available yet.", so the editor and PDF stay visible. Once
  a compile produces output or diagnostics, the panel opens at its full size
  as before (#608).

## [2.49.18] - 2026-12-06

### Fixed

- **A client that asks for JSON gets JSON, even on a page route.** Since
  2.49.17 a Writer page that cannot open its project answers with a short
  HTML page. A host's API client calling that route with
  `Accept: application/json` got the HTML page too; it now keeps the JSON
  refusal. Browsers (which accept HTML) still get the page (#606).

## [2.49.17] - 2026-12-06

### Fixed

- **A page Writer cannot open is a page, not raw JSON.** Opening Writer on a
  project that has no manuscript yet (for example one still being created)
  showed `{"error": "Writer workspace is not available"}` as the whole page.
  Page requests now get a short HTML page with the same status ("This project
  has no Writer manuscript yet"); API requests still get JSON (#603).
- **Claim numbers appear once their values exist.** A section previewed
  before the project's claim values were written kept showing `[claim:…]`,
  even after another section compile, because the preview cache ignored the
  values file. The cache now follows the claim values, so the next preview
  shows the numbers (#603).
- **The PDF is readable on a phone.** On a phone the PDF fits the page's text
  block instead of the whole sheet and renders at the screen's pixel density,
  so the text fills the width and is sharp. The desktop layout still fits the
  whole sheet (#603).
- **Dark mode: the PDF pane matches the editor.** Its background now uses the
  editor's background colour (#603).

## [2.49.16] - 2026-12-06

### Fixed

- **A new project's first open no longer shows a failed compile.** The section
  preview wrapped a section in a bare article preamble, so the first
  `\vclaim` (the starter abstract has two) stopped LaTeX with "Undefined
  control sequence" (latexmk exit 12). Previews now load the project's
  generated claim macros (`00_shared/claims_rendered.tex`) and fall back to
  placeholders for the writer's own macros (`\vclaim`, `\readwordcount`,
  `\scitextabletotal`).
- **A failed section preview says why.** It used to be shown as a failed
  request with "your session may have expired". It now carries the same
  diagnostics as a full compile (located on the section's own lines), an
  automatic preview no longer pops the log open, and a request failure is
  worded from its cause: signed out (401/403), unreachable, or a server error.
- **Writer fits a narrow host container.** Width rules follow the writer's own
  width (container queries), so with a host side panel open the toolbar wraps
  and Compile stays fully visible; the compile log is anchored to the writer
  instead of the window, so it no longer runs under the panel; and the PDF
  re-fits when its pane narrows (unless the user chose a zoom).
- **A phone can compile.** The phone toolbar hid Compile, Log and Draft/Full
  for a bottom bar that no longer exists. They are back, and pressing Compile
  on a phone shows the PDF pane (#601).

## [2.49.15] - 2026-12-06

### Fixed

- **New projects get the workspace, not the whole scitex-writer repository.**
  A project was a full clone of the template repository, which is
  scitex-writer itself: package source, tests, docs and tooling (~45 MB
  against ~1.5 MB of manuscript), all of it pushed to the project's remote by
  a host. Projects now come from a shallow, sparse clone of the manuscript
  tree, config, `.gitignore` and `README.md` (~2.8 MB with history). Links that
  are absolute or leave the workspace are dropped; the template no longer
  tracks the absolute `00_shared/scholar/library` link into its author's home
  (the per-machine link is created at runtime and is gitignored) (#599).
- **A workspace without `scripts/` passes the pre-compile check.** The compile
  scripts ship in the installed package since 2.49, but the tree check still
  looked for `scripts/shell` in the workspace and refused such projects with
  "Required directory missing"; it now checks the installed engine (#599).

## [2.49.14] - 2026-12-06

### Added

- **Link a number to its source from the editor.** Select a number, right-click
  "Link to source", pick the project file it came from (data files at the
  project root are listed, `GET api/claim-sources`), and press Link: the claim
  is registered through the existing `POST api/claims` and the number becomes
  `\vclaim{<name>}` (#597).

### Fixed

- **A first compile without a claim store builds the PDF.** A fresh project
  on a host with no Clew store (a compile sandbox without PostgreSQL, a new
  laptop, a host passing `ClaimsStore.none()`) was refused with
  `claims-render-failed`. The claims step now degrades: `claims_rendered.tex`
  holds no values, each `\vclaim{id}` prints `[claim:id]`, and the compile log
  says "No claims yet." (or how many claims are waiting for a store). A store
  that IS configured (`SCITEX_STORE_DSN`, a host store) but fails still stops
  the compile with its readable reason (#596).
- In a hub, the editor's claim endpoints (`api/claims*`) now run against the
  project's own claim store, as the compile already did; with no store for
  the project they refuse with a readable message instead of using the server
  process's store. A claim source outside the project is refused (400) (#597).

## [2.49.13] - 2026-12-05

### Fixed

- **Citing via Scholar works end to end in the editor's Cite panel.** Papers
  saved in Scholar with the project selected (the collection
  `<user library>/<slug>/`) are listed under "Saved in Scholar"; clicking one
  appends its entry to `00_shared/bib_files/bibliography.bib` (key
  `<FamilyName><Year>`, reused when the DOI is already present) and inserts
  `\cite{key}` at the cursor, so compile resolves it. On the hub the library
  is resolved through the host's `SCITEX_USER_HOME_PROVIDER` and the project
  slug, not a symlink in the service account's home.
- Clicking any reference card inserts `\cite{key}` at the cursor (it only
  selected the card before); Ctrl/Cmd-click still multi-selects.
- Enrich calls `scitex-scholar bibtex enrich` (metadata only, no browser) with
  a workspace-relative path and the right collection name, instead of the
  retired `bibtex <path>` form that failed with a CLI usage error. Its log is
  scrubbed of server paths.
- No Cite-panel message tells a hub user to run a shell command, and
  `api/scholar/status` no longer returns the library's filesystem path.
  `paper_id` values are checked to be one path component.

### Changed

- **Every compile entry point runs TeX through one confined runner**
  (`scitex_writer._compile._confine`). The section preview
  (`compile.content`), the script-driven manuscript / supplementary / revision
  compiles, the compile pool and the Python latexmk helper now share the same
  settings, which until now only the compile pool applied:
  - the working directory is the build or project directory, never the
    caller's (`compile.content` used to inherit it);
  - `openin_any=p`, `openout_any=p` and `TEXMFOUTPUT`: TeX reads and writes
    below its working and output directories only;
  - no shell escape (`shell_escape=f` and `-no-shell-escape`; the latexmk and
    3-pass engines passed `-shell-escape`) and no `latexmkrc` (`-norc`);
    tectonic runs with `--untrusted`;
  - the engine's environment is an allow-list (`PATH`, `HOME`, locale,
    `SCITEX_WRITER_*`, `SCITEX_CLEW_*`, `SCITEX_STORE_*`, the PostgreSQL
    client variables, TeX and container-runtime variables). Name further
    variables in `SCITEX_WRITER_ENGINE_ENV_PASSTHROUGH` (comma-separated).
- **A source that names a file outside the project is refused before
  anything is read** (exit code 77, with the file and the name). This covers
  `\input`, `\include`, `\includegraphics`, `\verbatiminput`,
  `\lstinputlisting`, `\bibliography`, `\openin` and their relatives, by
  absolute path or by `../`; the flattener applies the same rule to the files
  it inlines. The project is the directory holding `.scitex/writer`, or the
  enclosing repository; set `SCITEX_WRITER_CONFINE_ROOT` to name it. The
  installed package (engine and template) and the TeX distribution trees are
  always readable; a path is judged from the working directory, so the
  engine's own `./01_manuscript/base.tex` is inside the project.
- **Links leading outside the project** refuse the compile in a process that
  serves other people's projects (`DJANGO_SETTINGS_MODULE` set) and are
  allowed on a personal machine. `SCITEX_WRITER_CONFINE_LINKS=refuse|allow`
  states it explicitly.

  What changes for an existing project: packages that need shell escape
  (`minted`, `svg`, `epstopdf` conversion at compile time) no longer run, and
  an `\input` of an absolute path or of a path above the project is refused.
  Keep inputs inside the project and name them relative to it.


### Added

- **The Fig pane inserts figures made elsewhere in the project.** A
  "Project figures" list shows PNG/JPG/TIF images anywhere in the project
  root outside hidden directories and the writer workspace (FigRecipe output
  and its recipe, `scripts/*_out/`, `figures/`), newest first, with
  thumbnails. **Insert** links the image into `caption_and_media/` as the
  next `NN_<name>` (a relative symlink inside the project root, the
  media-provenance convention), writes a caption stub recording its source,
  and puts `Figure~\ref{fig:NN_<name>}` at the cursor. Inserting the same
  source again keeps its label. Python: `sw.figures.list_project()` and
  `sw.figures.add_from_project()`; HTTP: `GET api/project-figures`,
  `POST api/project-figures/add`. Thumbnails of linked media now render
  (the thumbnail handler checks the resolved file against the project root,
  and a requested name may not climb out of its base).


## [2.49.12] - 2026-12-05

### Fixed

- **`\vclaim` works again in projects created before 2026-08-18, with no
  edits to the project.** Their vendored `packages.tex` still loads the
  generated includes as
  `\IfFileExists{../../00_shared/claims_rendered.tex}{% \input{..}% }{}`.
  The flattener inlined the file inside that brace argument, so TeX tokenized
  the whole claims block before its own `\makeatletter` ran. The log opened
  with "Illegal parameter number in definition of ..." and every `\vclaim`
  then failed ("Use of \v doesn't match its definition", "You can't use
  `\spacefactor' in math mode"), so no PDF was built. The flattener now:
  - turns an `\IfFileExists{F}{\input{F}}{}` guard into a plain `\input{F}`
    (existence is already its job: it inlines F or writes a SKIPPED comment);
  - never inlines an `\input` that sits inside an open brace group. It keeps
    the `\input`, with the path made relative to the compile directory, so
    TeX reads the file at run time with its own catcodes. This also stops
    `\scitexfig`/`\scitextab` losing their `\input{\scitexfigdir/#1}` body
    in flattened builds.

## [2.49.11] - 2026-12-04

### Fixed

- **A failing provenance rule now names itself, the offending item and the
  fix.** Before, a compile stopped with only "Provenance check failed (a check
  is set to error and found a violation)". `run_provenance_checks.sh` now
  prints one line per failing rule:
  `PROVENANCE-FAIL rule=<rule> | item=<item> | fix=<fix>`, where `<rule>` is
  the config key that sets the check's level. The compile diagnostics turn each
  of these lines into an error with `cause: provenance-check-failed`, the rule
  and item as the message and the fix as the hint, so the editor shows it.
  When a rule stopped the compile before LaTeX ran, the console is no longer
  parsed as a TeX log, so no "unknown" error appears next to it.

## [2.49.10] - 2026-12-04

### Fixed

- **A refused or failed compile says why in the editor.** The compile status
  (`GET api/compile/status`) now carries `failure: {reason, title, next_step,
  detail}` worded from the event-log reason (claims render, LaTeX errors,
  timeout, missing workspace, ...; one map in
  `_compile/_diagnostics/_outcome.py`). The editor keeps that title visible
  beside the status lamp after the log panel is closed (click it to reopen the
  log) and heads the log panel with the reason and its next step. A claims
  render refusal is no longer recorded a second time as an `exception`
  failure, and its diagnostic names its cause instead of `unknown`. Compile
  results from `run_compile_script` carry `reason` too.
- **`GET api/annotations` no longer answers 500 when the annotations store is
  unavailable** (unreachable, or tables not provisioned for the app role). It
  returns 200 with an empty list and `available: false`; `POST` returns a
  well-formed 503 (`reason: annotation-store-unavailable`).

## [2.49.9] - 2026-12-04

### Added

- **`scitex_writer.compile.claims_store_scope(store)`: a host's claim store
  for a block, for callers that cannot pass `claims_store=`** (MCP tools,
  `project_dir`-only APIs). Inside the block:
  - with a store, every claim operation, compile and engine subprocess uses
    that store when it is not given one;
  - with `ClaimsStore.none()`, claim operations and compiles of manuscripts
    with registered claims refuse with the no-store message, and nothing falls
    back to the process environment's store.

  The block is context-local: enter it in the thread or task that does the
  work.

## [2.49.8] - 2026-12-04

### Fixed

- **The compile's subprocesses use the compile's claim store too.** 2.49.7
  rendered claims from the host's project store in-process. The engine
  (compile.sh) and its python steps, among them the provenance checks, the claims
  render step and the `clew` CLI, are subprocesses, and context variables do not
  cross a process boundary. They opened the server's OWN store: on the dev hub
  that is the shared cards store, so the provenance gate aborted the compile
  with "claim store is unreachable". The compile now hands its engine
  subprocess the same store through the subprocess's own environment, a
  per-call dict; the server's environment is never modified:
  - a host store goes in as clew's selectors (`SCITEX_STORE_DSN`,
    `SCITEX_CLEW_PROJECT`);
  - a host without a store has both REMOVED, plus
    `SCITEX_WRITER_CLAIMS_STORE=unavailable`. Writer's checks then report "no
    claim store is configured for this project on this server" instead of
    opening any store.

  Without `claims_store=` nothing changes.

## [2.49.7] - 2026-12-04

### Fixed

- **The hub editor's compile renders claims from the project's own claim
  store** (#578). On SciTeX Cloud the editor's full compile failed for every
  manuscript with registered claims: claims were read from the store the
  server process's environment names, and the hub has none. The compile now
  takes the store from the host through writer's public interface:
  `scitex_writer.compile.manuscript/supplementary/revision(...,
  claims_store=ClaimsStore(dsn=..., project_scope=...))`. The editor handler
  resolves `scitex_sdk.host.store_access(request, project_id)` while the
  request is in hand and passes the plain values into the compile thread,
  which enters `scitex_clew.project_store` there. The process environment is
  never modified, so concurrent compiles of different projects each read only
  their own store. The shell pipeline's own claims step does not re-render a
  file the compile just rendered from that store (matched by sha256).
- **No claim store on the host: a clear refusal.** With `ClaimsStore.none()`
  and registered claims the compile returns `success: false` saying no claim
  store is configured for this project on this server (ask the
  administrator). Nothing is rendered, so no stale `claims_rendered.tex`
  ships. A `claims.json` listing no claims (the project template) still
  compiles.
- Without `claims_store=` (CLI, MCP, scripts) the environment-resolved store
  is used exactly as before. Requires scitex-clew >= 0.42.2 (floor raised).

## [2.49.6] - 2026-12-03

### Fixed

- **A moved checkout's claims follow the move, status kept** (#576).
  Claims recorded in a checkout that no longer exists are relocated to this
  one with `clew.relocate_claims`, which rewrites `file_path` and
  `source_file` and keeps each claim's verification status. Rows of another
  live checkout (the main tree, seen from a linked worktree) are left
  alone. Idempotent; reported as `RELOCATED`. Requires scitex-clew >= 0.41.0
  (floor raised), which also makes a linked `git worktree` share its main
  checkout's claim scope.
- `create-project` prints a runnable compile hint:
  `scitex-writer compile-manuscript -p <path>`, path quoted (#575). The
  printed `compile-manuscript <path>` failed with "Got unexpected extra
  argument". Project URLs now point at `scitex-ai/scitex-writer`.
- Release only: the release-identity tests wait for a fixture driver to
  become ready with a 60 s ceiling instead of a 3 s wall clock, so a loaded
  runner no longer fails the release before any signal is sent (#572).

## [2.49.5] - 2026-12-03

### Fixed

- **Compile jobs reach the sandboxed workers when the web process runs as
  another uid** (#571). The workers run as uid 1000 and claim a job by
  renaming it out of `queued/`. A web process of another uid (root in a dev
  container without a `USER`) staged jobs they could neither claim nor write:
  every job waited until it expired, with no error. Set
  `SCITEX_WRITER_COMPILE_SPOOL_OWNER=uid:gid` and a root web process chowns
  the pool directories and each staged job to that owner before enqueue.
- **A job no worker could claim is refused loudly instead of queued.** Before
  staging, the submitter compares the live workers' uids (owners of their
  heartbeat files) with the uid the job would have. A mismatch is a 503
  `writer.compile_misconfigured` (not retryable, logged) and nothing is queued.

### Added

- `scitex_writer._rest._pool.build_parser()`: the compile worker's command
  line, so a host can check its container arguments against it.
- The compile-worker image creates `/spool` owned by `1000:1000`.

## [2.49.4] - 2026-12-03

### Fixed

- **A compile from another checkout no longer downgrades verified claims**
  (#563). Claims were looked up by absolute path prefix, so a checkout at
  another path (a linked `git worktree`, a moved directory) saw none of
  them, re-imported every one from `00_shared/claims.json`, and the
  re-registration reset each from `verified` to `registered` (shown as
  suspect), in the shared scope too. Claims are now looked up by clew
  project scope plus the repo-relative manuscript directory, recorded in
  the claim's writer metadata as `manuscript` (older rows are matched by
  writer's layout). Paths recorded in another checkout are rebased for
  display and for the export, so `claims.json` is the same in every
  checkout.
- An import registers only ids the clew scope has never seen. A retired
  claim still listed in an old `claims.json` is not revived, and a claim
  the scope holds for another location is not overwritten; both are
  reported.
- A moved checkout keeps its claims and their status: they are found by
  scope, and their recorded paths are rebased onto the new location for
  display and the export. Rewriting the stored paths themselves follows
  with scitex-clew 0.41 (`clew.relocate_claims`).

## [2.49.3] - 2026-12-03

### Fixed

- Release only: the release workflow runs its test and build jobs on the
  qualified compute-01 runners (#565). This is the first published 2.49
  release. 2.49.0, 2.49.1 and 2.49.2 were tagged but never reached PyPI.
  2.49.0 stopped at the org driver's byte pin of the updated
  release-identity helper. 2.49.1 and 2.49.2 waited in the queue for the
  saturated compute-02 runner label until they were cancelled. 2.49.3
  contains everything listed under 2.49.0 to 2.49.2.

## [2.49.2] - 2026-12-03 (tagged, not published)

### Deprecated

- `workspace_layout.compile_script()` is back as a deprecated alias (it was
  removed in 2.49, which broke importers such as the hub). It returns the
  pre-2.49 vendored script path as before and raises `DeprecationWarning`.
  It will be removed in 2.51. Use `engine_script()` with `engine_env()`,
  or `scitex_writer.compile.<doc_type>()`.

## [2.49.1] - 2026-12-03 (tagged, not published)

### Fixed

- Release only: the release workflow uses the organisation release driver
  that registers 2.49's updated release-identity helper. 2.49.0 was tagged
  but never published: its release run stopped at the driver's byte pin of
  that helper. 2.49.1 has the same package contents as the 2.49.0 notes below.

## [2.49.0] - 2026-12-03 (tagged, not published)

### Changed

- **The compile engine is the installed package; projects carry no scripts.**
  Upgrading Writer is now `pip install -U scitex-writer` and nothing else.
  `compile.sh`, `scripts/` and `config/load_config.sh` ship in the wheel, and
  every compile (CLI, Python API, MCP, Django editor, Makefile) runs them
  against the workspace. The workspace keeps only what the author owns: text,
  styles, media and `config/*.yaml`. The engine writes its step logs to
  `<workspace>/logs`.
  - New workspaces are created without `compile.sh` and `scripts/`.
  - Existing projects keep compiling: their old copies are ignored. To remove
    them, run `scitex-writer update-project --yes` (preview without `--yes`).
    Removing them is optional.
  - Run the engine's `compile.sh` directly with `SCITEX_WRITER_PROJECT_ROOT`,
    or name an unreleased engine with `SCITEX_WRITER_ENGINE_ROOT`.
  - Removed: the vendored-script refresh (`refresh_vendored_scripts`), the
    re-vendor in `update-project`, the vendor stamp
    `00_shared/.scitex-writer-vendored-version`, the version-freshness gate
    (`SCITEX_WRITER_VERSION_FRESHNESS`) and
    `workspace_layout.compile_script()`. Use `engine_script()` and
    `engine_env()` instead.

### Added

- The compiled PDF now records the versions that built it. `/Creator` is
  `SciTeX Writer vX.Y.Z (scitex vA.B.C)` and `/Producer` is
  `SciTeX Writer vX.Y.Z`. These are written on every compile.
- A small grey footer line on the last page only: `Compiled with SciTeX Writer
  vX.Y.Z · scitex vA.B.C`. It is a zero-size overlay, so the page count and
  layout do not change. It is on by default. Turn it off with
  `signature_footer: false` (project or user `config.yaml`) or
  `SCITEX_WRITER_SIGNATURE_FOOTER=0`. When this footer is drawn, the older
  opt-in per-page footer is not added.

### Fixed

- The diff PDF now compiles where the main document does. It used to require
  `latexmk` on the host and failed with "latexmk not found" on hosts where the
  manuscript compiled in the pinned TeX Live container. The diff compile now
  uses the main compile's backend order: native `latexmk` first, then
  `apptainer`/`singularity` with `texlive.sif`
  (`SCITEX_WRITER_TEXLIVE_APPTAINER_SIF`, else
  `~/.scitex/writer/containers/texlive.sif`), with the enclosing git work tree
  bound.
- Diff pipeline: a failed or impossible diff compile no longer deletes a
  git-tracked diff PDF. `latexmk` availability is checked before the diff
  `.tex` is written, so a host without latexmk leaves every existing output
  untouched. After a real compile failure, an untracked stale diff PDF is
  still removed, but a tracked one is kept and the error names it as STALE.
  The shell `process_diff.sh` applies the same rule.
- The media-provenance check no longer counts the compile's own JPEG
  derivatives (`caption_and_media/jpg_for_compilation/`). At
  `level=error` they failed the second compile of every project.

## [2.48.0] - 2026-11-29

### Added

- `/api/v1/writer` REST API (`scitex.apis` entry point `writer`, scitex-sdk
  operation contract), with three operations:
  - `writer.compiles.create`: a 202 Job that compiles an uploaded source
    bundle;
  - `writer.jobs.get`;
  - `writer.compiles.get`: the PDF and the log tail, kept for 24 h.

  All three are `public_eligible`. The compile runs out of process, in a
  sandboxed worker pool fed through a spool directory
  (`SCITEX_WRITER_COMPILE_SPOOL`). The worker is the new
  `scitex-writer api serve-compiles` command. Shell escape is off, file
  access is paranoid, and rlimits plus a wall timeout apply. Bundles are
  validated before spooling: safe relative paths, a closed extension list,
  size and count caps, and refusal of `\write18`/Lua/pipe primitives. See
  `docs/05_DESIGN_PUBLIC_COMPILE_POOL.md`.
- Requires `scitex-sdk>=0.5.0`.
- `scripts/containers/Dockerfile.compile-worker`: the sandbox image for the
  compile worker (TeX Live, latexmk, biber, a bare python3).

## [2.47.1] - 2026-11-29

### Fixed

- The version diff (`compile diff`, run by every compile) works in a writer
  project nested in a larger repository (`<repo>/.scitex/writer`) (#551). It
  failed with "`02_supplementary/supplementary.tex` does not exist at commit
  X" because the old version was looked up from the repository top level, so
  such projects never regenerated their `*_diff.tex`. Its latexdiff header
  names both sides by `<commit>:<project path>` instead of the temp file that
  held the old version (`%DIF DEL /tmp/tmpXXXX.tex ...`), which named the
  build host and changed on every run.

## [2.47.0] - 2026-11-28

### Added

- The template a new project is cloned from is configurable (#550): `Writer(...,
  template_url=...)`, `clone_writer_project(..., template_url=...)`, or the
  `SCITEX_WRITER_TEMPLATE_URL` environment variable (any URL or path `git
  clone` accepts: a mirror, a self-hosted copy, a local bare repository). The
  public GitHub template stays the default. Offline hosts and tests no longer
  need the network to create a project.

### Fixed

- The generated `.tex` files most projects commit (the flattened
  `manuscript.tex` / `supplementary.tex`, `00_shared/clew_rendered.tex`, the
  `*_diff.tex`) no longer name the absolute path of the checkout that compiled
  them (#547). `\clew@link` is made project-relative at render time (a file
  outside the project is shown as `external: <file name>`); figure
  `\includegraphics` and table `\input` paths are `./`-relative to the project
  root; flatten comments and the latexdiff header name files by project path
  (and commit, for the diff). Tectonic gets the project root on its search path
  (`-Z search-path`) instead of absolute paths in the file. Previously every
  rebuild in another checkout rewrote these tracked files and they leaked the
  authors' home, scratch and worktree paths.
- `git_strategy="parent"` now removes the template clone's `.git`, as its
  documentation says ("use parent git repository") (#549). The clone kept its
  own repository, so the enclosing project committed `.scitex/writer` as a
  gitlink with no `.gitmodules`: the project's repository held a dangling
  pointer instead of the manuscript, and the workspace's origin was the
  template repository. Only `"origin"` keeps the template history now.

## [2.46.0] - 2026-11-28

### Added

- `ensure_workspace` (and `scitex-writer create-project`) complete a workspace
  that holds manuscript content but no engine — the layout a project template
  ships when it provides only the text in `.scitex/writer/`. Every template
  entry the workspace lacks is added; nothing that exists is replaced, the
  template's example figures and tables are left out, and template links that
  would leave the workspace are skipped. Repeat calls keep the author's edits.
  Previously such a workspace was returned unchanged and could not compile.

## [2.45.3] - 2026-11-28

### Fixed

- A project nested in a repository now compiles on its first run wherever the
  repository lives (#535). The LaTeX container bound only the project
  directory, but project media are symlinks into `<repo>/scripts/`, so outside
  an auto-bound path ($HOME, /tmp) -- a clone on /scratch, a CI runner's work
  dir -- the first `\includegraphics` failed, latexmk stopped after one pass,
  and the artifacts gate reported "front matter shows 0 tables but the compile
  counted N". The container now binds the enclosing git work tree.
- The artifacts gate no longer counts an `\includegraphics` inside a macro or
  environment definition as a figure; a figure-free document whose style
  defines an optional icon macro failed with "1 \includegraphics referenced
  but the PDF embeds ZERO images" once poppler was installed.
- The table-total mismatch hint names the usual cause (a LaTeX error that
  stops latexmk before its rerun) instead of asking for another compile.
- Subprocess coverage is configured via `patch = ["subprocess"]` in
  `pyproject.toml` (coverage >= 7.10); test collection no longer installs a
  `*_subprocess_coverage.pth` hook into site-packages or overwrites the
  caller-owned `COVERAGE_PROCESS_START` / `COVERAGE_FILE` variables.

### Added

- `poppler-utils` is declared as a system dependency; the artifacts gate's
  figure-embedding and PDF-text checks need `pdfimages` / `pdftotext`.

## [2.45.2] - 2026-11-27

### Added

- The plugin manifest declares `mount_policy.requires_project: true`. Every
  Writer page works on one project, so a host's generic plugin mount can send
  a signed-in user who has no project to its create-project page instead of
  showing the leaf's `404 {"error": "Project not available"}`. Hosts that do
  not know the key ignore it.

## [2.45.1] - 2026-11-27

### Fixed

- A compile no longer writes claims to a store it was not told about (#516).
  With `SCITEX_STORE_DSN` unset, claims resolved to the fleet's central store
  (`scitex-primary:55432`); require scitex-dev >= 0.67.0, whose default is
  the per-user local store, and name the resolved target (credential-free)
  in every MIGRATING / IMPORTING notice and in an INFO line before claims are
  registered. The unreachable-store error says which store was used.

## [2.45.0] - 2026-11-26

### Added

- Every compile now writes `<pdf stem>.pdf-anchors.json` beside the PDF
  (e.g. `01_manuscript/manuscript.pdf-anchors.json`): the page and box of each
  `\vclaim` in that PDF, in the scitex-live-paper `pdf-anchors.json` format
  (`{"pdf_sha256", "anchors": {id: {"page", "bbox": [x0, y0, x1, y1]}}}`, page
  1-based, PDF points from the bottom-left corner). Before, only a
  demo-specific script produced this file, so a Live Paper reader showed every
  claim of a real manuscript as "registered" and a click could not reach its
  text. `\vclaim` records where its text starts and ends with `\pdfsavepos`
  (written to the `.aux` at shipout) and, in a paragraph, the left edge of the
  line; `scripts/python/emit_claim_anchors.py` turns the records into boxes.
  A claim that wraps gets one box per line (`rects`), also across a page or
  column break; `bbox` is the union on the page where it starts. A claim
  printed more than once lists every place in `occurrences` and is anchored at
  the first in reading order. Tectonic now keeps its intermediates so the
  `.aux` is there to read.

### Fixed

- The supplementary title page now prints the keywords from
  `00_shared/keywords.tex`, the same file the manuscript prints.
  `02_supplementary/base.tex` input no keywords file before.
- A stray glyph (a breve in T1) no longer appears before the supplementary
  word-count line. `formatting.tex` read the word-count files on a stream
  named `\wordcount`; `\newread` made that name a `\chardef`, so the
  supplementary template's `\begin{wordcount}` typeset character
  <stream number>. The stream is now `\scitexwordcountstream`, and
  `wordcount` is a real environment (an unindented small paragraph), so
  existing projects' own `02_supplementary/contents/wordcount.tex` render
  correctly after `update-project`.
- Citation gates: `\cite{#1}` inside a `\newcommand` body is no longer
  counted as a citation (it was reported as unlinked) (#527).
- Citation gates: without `SCITEX_WRITER_COMPILED_TEX`, the fallback scan now
  skips sources that are never built (`legacy/`, `archive/`, `logs/`,
  `builds/`, `export/`, `_minted/`, `.git/` below the project root, and
  `*_diff.tex`). The citation-trust check passes its cited keys to
  scitex-scholar, so scholar no longer re-scans the tree on its own and only
  cache misses are looked up (#528).
- Citation trust: the scitex-scholar status `lookup_failed` (the metadata
  service rate-limited or failed the lookup) is reported as "could NOT be
  checked", as a warning, and is never cached. It used to arrive as
  `unverified` "weak title match" and was cached for 30 days
  (scitex-ai/scitex-scholar#314).

## [2.44.5] - 2026-11-26

### Fixed

- Text copied from a pdfTeX-built PDF lost its word spaces and its `ff`/`fi`
  ligatures ("additionalauthore\x1bort"). With `T1` fontenc and no outline EC
  fonts, pdfTeX embedded bitmap Type3 fonts without a Unicode map. The new
  `00_shared/latex_styles/pdf_text.tex` (loaded from `packages.tex`, pdfTeX
  only) uses Latin Modern when the default Computer Modern family is active,
  maps glyphs to Unicode (`glyphtounicode`, `\pdfgentounicode=1`) and emits
  real space glyphs (`\pdfinterwordspaceon`).

## [2.44.4] - 2026-11-26

Publishes the 2.44.2 and 2.44.3 content (both tags failed the release gate and
stay unpublished) together with the fixes below. The release workflow now uses
the shared release driver revision that pins the 2.44.3 runner cleanup.

### Fixed

- Supplementary title page: the title appeared twice, as
  `<title> Supplementary Material for: <title>` (#518). elsarticle's `\title`
  appends instead of replacing, and `02_supplementary/base.tex` called it after
  `00_shared/title.tex` had already called it. `base.tex` now reads the shared
  title inside a group where `\title` only records its argument, then sets
  `Supplementary Material for: <title>` once. This also fixes the running title.
- `compile_supplementary.sh` called an undefined `log_error` on the
  provenance and claims-render failure paths, so a failing check aborted with
  exit 127 instead of its message. It now uses `echo_error`.

## [2.44.3] - 2026-11-22

- Publish the fixes from the unpublished 2.44.2 tag.
- Allow the release runner to remove its own read-only virtualenv cache directories after tests.

## [2.44.2] - 2026-11-22

### Fixed

- Count numbered tables from LaTeX, including inline tables, in manuscript and supplementary front matter.
- Check the displayed table count against the final LaTeX pass on full builds and document the check in the bundled Writer skill.
- Verify staged documentation bytes before preparing review patches.

## [2.44.1] - 2026-11-19

Release of the 2.44.0 content. The 2.44.0 tag failed its release test gate
(7 tests in `test_check_clew_verify.py` on the release SIF) and stays
unchanged and unpublished.

### Fixed

- `test_check_clew_verify.py`: the fake `clew` used `#!/usr/bin/env python3`,
  but its subprocess gets a minimal `PATH`. In the release SIF, Python lives
  only in `/opt/venv-3.11`, so the fake could not start. It now names the
  test interpreter (`sys.executable`) directly.

## [2.44.0] - 2026-11-19

### Changed

- Claims are stored in scitex-clew, the one claim store (#502).
  `writer_claim_add`, `sw.claim.add` and `POST api/claims` register through
  `scitex_clew.add_claim`. `00_shared/claims.json` is now a derived export,
  and a legacy writer-owned file is migrated on first read, with a warning.
  Without clew, or with the store unreachable, claim calls fail with
  `error_kind: "clew_unavailable"`. There is no JSON fallback.
- Claim fields use clew's native columns (`scitex-clew>=0.35.0`).
  `claim_value` holds only the display string. The located value,
  `source_keys` and `tolerance` are clew's own fields, so `clew verify` and
  live-paper's clew evidence provider re-read located values themselves.
  The writer type, value, context and test are stored in clew `metadata`
  (`scitex-writer-claim/2`). Rows in the older JSON-envelope format
  (`scitex-writer-claim/1`) are still read.
- Every clew call passes `project_root=`, and the locked `chdir` into the
  project is gone. The root is resolved by clew's own rule. For a
  `<project>/.scitex/writer` workspace, resolution starts at `<project>`,
  so a manuscript's claims share the clew scope of the study runs that
  produced their sources. Before, they were scoped to the workspace
  template's own `pyproject.toml` and `.git`, and `clew verify` run at the
  study root did not see them.

### Added

- Value-vs-source gate (#502): `source_keys` locators (JSON Pointer or
  CSV/TSV cell) and tolerances. A claim that contradicts its source is refused
  at registration. `check_claim_values.py` re-checks every located value
  before compile, and is also available as `writer_claim_check_values` /
  `sw.claim.check_values`.

### Fixed

- `\vclaim` works in a compiled PDF again.
  - `claims_rendered.tex` doubled its `#` to `##` for an older
    `\IfFileExists{..}{BODY}` wrapper. `packages.tex` and the flattener now
    load it with a plain top-level `\input`, so every `\vclaim` failed with
    "You can't use `macro parameter character #'". The file now uses single
    `#`. The pdflatex smoke test used to collapse `##` by hand before
    compiling, so it never compiled the real file. It now compiles the file
    as rendered.
  - `\vclaim{acc_mean}` looked up the raw id while the macros are stored
    under the sanitised id (`accmean`). Every id containing punctuation
    therefore rendered as `[claim:acc_mean]`. The id now resolves through
    `v@claim@id@<id>`.
  - `\vclaim` is robust, so it is safe in captions and section titles.

  The rendering moves to `_claim_render.py`.
- A new project no longer logs "MIGRATING legacy claims.json" for the
  empty `claims.json` that the project template ships. A legacy file with no
  claims becomes the derived export without a notice or a `.pre-clew`
  backup.
- A p-value between 0.001 and 0.01 rendered without its relation
  (`p 0.003`). It now renders as `p = 0.003` (APA: `p = .003`).
- The pre-compile clew gate now reports clew's exit codes 14-24 by name
  (for example `VALUE_MISMATCH` or `STALE_LINEAGE`) instead of
  `clew exited N`.
- `check_dependancy_commands.sh`: accept a `--version` probe that exits
  non-zero but names the tool with a version (latexdiff 1.3.1a in the TeX Live
  SIF exits 255) (#505).
- `check_media_provenance.py --require-under-scripts`: in a vendored
  `<repo>/.scitex/writer` workspace, accept media resolving under the research
  repo's `scripts/` (#505).
- Prepare source-bound offline documentation patches for normal PR review with
  read-only CI permissions, instead of attempting protected-branch pushes.
  Retain a failing drift check until generated changes are reviewed and committed.

## [2.43.22] - 2026-11-16

### Fixed

- Align release admission and the Writer executor with one immutable shared
  provider revision using its existing trusted-account policy. Retain the
  registered runtime/image, complete test matrix, leaf scripts and publisher
  gates. The failed 2.43.21 tag remains unchanged and unpublished.


## [2.43.21] - 2026-11-16

### Fixed

- Explain empty figure/table lists and captions without matching images, with
  guidance for the selected document's caption-and-media folder.
- Replace failed thumbnail images with a readable, wrapping status while
  preserving scoped resource URLs, drag payloads and explicit insertion.

### Documentation

- Refresh version-bound offline HTML and add a strict receipt-backed build
  command. Failed bundle delivery is no longer reported as a successful job.
- Clarify caption-based editor media discovery and distinguish missing media
  from unavailable previews in the owning skill, linked from the editor guide
  and README. Add an orphan-image behavioral regression.
- Keep every generated offline HTML/CSS resource in normal source archives and
  wheels; verify installed local references, including fonts, icons and source links.

## [2.43.20] - 2026-11-04

### Fixed

- Keep the public Python API catalog stable before and after lazy `Writer`
  imports by advertising declared exports instead of incidental backing modules.
  Direct submodule imports and the public `Writer` class retain their identity.
- Give each artifact-import CI run fresh owned build and clean-install virtual
  environments, preserving the source-to-sdist-to-wheel and shipped-recipe checks.


## [2.43.19]

### Added

- Mandatory private Unix-socket PostgreSQL for ordinary, nightly and SIF test
  runs, retaining the production-system-ID refusal and owned cleanup.
- Release-boundary controls in ordinary test space, with metadata fixtures
  generated from a real wheel of the current tracked source.
- LivePaper public rich-PDF consumer adapter with Writer-owned project/CSRF
  translation, locked-target checks and single persistence per box gesture.
- Reproducible contributor frontend builds using public SDK and LivePaper
  wheel helpers, with SDK>=0.3.17 and LivePaper>=0.2.20 requirements.

### Fixed

- Defer release-driver cancellation until the owned child PID, group and kernel
  birth token are fully registered, preventing early interrupts from leaving
  live descendants or held output pipes.
- Inherit shared semantic text colors instead of cyclic self-references, and remove leaf header sizing/picker palette overrides. Updated assets use automatic content versions.
- Serve packaged global, document and recursive help before configuration,
  dependency checks, initialization or filesystem writes. Real compilation
  still refuses missing yq.
- Preview the current section using the existing snippet compiler, preserving
  explicit full-manuscript compilation and separate PDF artifacts.
- Launch packaged compilation scripts through Bash when execute bits are
  missing, and preserve the canonical manuscript title across TeX groups.
- Activate the PDF pane initially, combine PDF tools into one menu, distinguish
  Monaco gutter edges and require explicit or dragged reference insertion.
- Build figure/table thumbnail links from the mounted request path and authorized project identity, preserving standalone working-directory context. Mounted panes no longer request an unscoped root `/api/thumbnail`.

## [2.43.18] - 2026-11-01

- Use the server-authorized session project for collaboration presence when the picker selection is absent from the URL.
### Fixed

- Handle Ctrl+wheel font changes in the capture phase before Monaco consumes the event.
- Mark the initial PDF rail button active at first paint.
- Rebuild frontend assets with the merged immediate theme-toggle fix.


## [2.43.17] - 2026-10-23

### Fixed

- Cite pane sits on the app surface: cards use the secondary face + token
  borders, badges are quiet outline chips, the selected manuscript/library
  tab is primary text + accent underline (was invisible light literals).
- Enrich is the scitex CTA (navy/gold fill) with icon-label gap.
- Collab pane branches on `appMode`: Hub shows review-based copy instead
  of the false "not on a shared host"; standalone keeps the pointer.
  No fake presence.
- Rail selection is a left-edge vertical accent bar, not an underline;
  hover is text-only.
- Removed the dead editor|rail drag resizer (no JS behind it; rendered
  as a stray full-height accent line).
- Compile carries the scitex CTA accent (navy light / gold dark) with
  contrast-safe text (supersedes mono-unification).

## [2.43.16] - 2026-10-23

### Fixed

- Monaco dark surface matches the app's bluish-gray chrome: writer-dark
  editor/gutter background `#0d1117` -> `#161b22` (the
  `--bg-secondary`/`--toolbar-bg` token), so the editor sits flat against
  the toolbar + preview pane instead of a black box (operator 2026-10-23)
  (#475).

### Changed

- Compile and Log toolbar buttons use the shared extra-small spacing token
  between their icon and label.
- Version the editor stylesheet URL with the leaf version so reloads fetch the
  current release's styles.

- Editor toolbar condenses into the overflow hamburger with aligned 32px
  row heights; Draft/Full compile labels read the live section title
  (`Abstract`) and `Manuscript`; Monaco gains writer-dark/writer-light
  themes + Ctrl+wheel font step; annotation tools move into a hamburger
  with shortcuts; the dead Bibliography tab is dropped; the rail switches
  the large preview pane across PDF/fig/table/collab/history + Claims
  (operator 2026-10-23) (#474).

## [2.43.15] - 2026-10-23

### Fixed

- Tab chrome follows the operator short-tile decision (2026-10-23): tab and
  in-app header titles read `Writer` (tile label and header are one short
  string; the favicon carries the brand). In-app `writer_label` decoupled
  from the manifest label.
- Brand mark is the SDK official white-on-navy mark in every mode: the
  leaf-local `writer/favicon.*` set is deleted and the shell fallback
  serves the SDK SSOT (`_branding_head.html`).

## [2.43.14] - 2026-10-22

### Fixed

- PDF viewport fills the whole preview pane while the PDF view is showing:
  the preview tab header and annotation toolbar float as overlays on
  desktop, closing the 86px gap with the editor height (CCT4433) (#464).
- Dark chrome goes cool: warm `#1e1e1e/#252526/#2d2d2d` surfaces become the
  fleet shell's GitHub-dark neutrals, so the editor no longer reads
  brownish next to the gold accent (operator 2026-10-22).

### Changed

- Chrome follows the SDK shell theme (scitex navy light / gold dark) via
  shell variables with shell-literal fallbacks; Compile stays
  monochrome-dark in both themes (#465).
- Draft vs Full compile modes read `Draft (current section)` /
  `Full (whole manuscript)` in the select, hints, and both locales (#465).
- Right inspector starts dropped and toggles from the toolbar overflow row
  (#465).
- Bottom Save/Log/Compile action bar removed: the desktop toolbar already
  carries all three actions, including its stylesheet link and TypeScript
  wiring (#465).

## [2.43.13] - 2026-10-19

### Changed

- Editor preview and viewer PDF toolbar buttons collapse into one hamburger
  menu (`#btn-pdf-menu`) with per-item shortcuts; op button IDs unchanged
  (CCT4485) (#454).

## [2.43.12] - 2026-10-18

### Fixed

- Header shows the full `SciTeX Writer` title (manifest label), and the editor
  accent is scitex navy in light mode / scitex gold in dark mode — the odd blue
  is gone (operator mandate).
- Editor declutter: Draft/Full is a quiet select, Markup and pen tools are
  ghost buttons, the centre icon row collapses into an overflow disclosure,
  and the details inspector starts collapsed on first visit. Compile keeps the
  one accent.
- Compile button goes monochrome, off the gold accent (#448).
- Highlight annotation cards go square (CCT4372) (#449).
- Overleaf extraction root resolves when TMPDIR is a symlink (#447).

### Changed

- The editor header now speaks the shared scitex-ui app-header contract: the row is `.stx-app-header`, the title/version/actions slot carry the canonical class names, and the SDK's `css/app/app-header.css` is loaded by the header partial. Writer's own stylesheet keeps only what the shared sheet does not cover (the identity grouping and the picker control's phone sizing), so the row has one definition instead of two.
- The vendored scripts read their project root from `SCITEX_WRITER_PROJECT_ROOT` (fleet convention) instead of the unprefixed `PROJECT_ROOT`, and the scitex-dev §6a exemption in `pyproject.toml` is gone with it. The old name is still honoured for one migration cycle — a workspace that exports it keeps compiling — but never silently: reading it prints a warning naming the replacement. `manage_builds --help` now names the new variable too.

### Added

- Vendored shell completion as a drop-in module (contract v1) (#435).
## [2.43.11] - 2026-10-17

### Added

- Leaf migration Slices 1+2: SDK-only Django running, jail declaration
  (CCT 2786) — content requests keep project access and CSRF checks.
- Release pipeline pins the writer-release-sif to the qualified ci-cpu
  image with prebuilt venvs.

### Fixed

- Runtime state stays local-only: `.gitkeep`/README untracked, star
  gitignore with no exceptions, session fixture ensures the runtime
  gitignore (PS-234), function-scoped fixture isolation (STX-TQ004).
- One assertion per test in the header title pin (STX-TQ007).

## [2.43.10] - 2026-10-03

### Fixed

- Show Hints once inside the Details panel's Compilation group alongside Draft and Full, preserving hint callbacks and document state.
- Declare the pytest-testmon prerequisite used by the canonical pre-push gate and isolate archive-pipeline fixtures from inherited Git environment variables.

### Added

- Expose a guarded, leaf-owned Writer workspace renderer and v2 routes for generic SDK hosts. Content requests retain project access and CSRF checks without changing navigation's selected project.

## [2.43.9] - 2026-10-03

### Fixed

- Initialize the empty editor and Details panel without automatic project requests when no project directory is declared; declared projects retain normal loading.
- Exclude only the three generated compilation logs from release artifacts while retaining the complete declared compiler-script payload.

### Changed

- Validate genuine core metadata 2.5 without accepting unqualified import declarations.
- Run release tests and builds through the pinned shared workflow using the preflight-resolved source commit, then use the hosted interpreter for the existing verified OIDC publisher.

## [2.43.8] - 2026-10-03

### Fixed

- Standalone Writer now uses the SDK settings and local project provider with database configuration normalized for Django.
- Workspace rendering reads the SDK project selection without persisting it; explicit project changes retain normal persistence.
- Require the published SciTeX SDK 0.3.1 with the standalone runtime and frontend fixes.
- Restore the Compilation and Import/Export controls in the mobile Details panel.

## [2.43.6] - 2026-09-17

### Fixed

- Made compiled PDF provenance use the running source tree's version when an editable install's distribution metadata is stale.
- Made compile and re-vendor paths render the same version-stamp template, preventing contradictory version claims in one PDF.

## [2.43.5] - 2026-09-17

### Added

- **`scitex-writer create-project <dir>` — the first step had no verb.** A clean-venv first
  run could not create a project at all: `create-project` / `init` / `new` / `create` /
  `init-project` all answered "No such command", and `show-usage` told the reader to `git clone`
  the personal repository by hand. The verb wraps the public API (`ensure_workspace`), prints the
  WORKSPACE path (`<project>/.scitex/writer`, where `compile.sh` and the content live, while the
  root is what the compile/editor entry points accept), and is idempotent — an existing workspace
  is reported and left alone with no re-clone and no network. `--dry-run` previews and touches
  nothing; a directory that already has files refuses without `--yes` and names the flag;
  `--json` for machine callers. `show-usage`'s Setup section names the verb now
  (blocker #1 of the standalone-readiness card, measured 2026-09-02).

### Fixed

- **Both compile paths now read ONE verdict.** The runner and `run_compile_script` each carried
  a local exit-code judgement, and they had drifted apart: a clean exit that produced nothing was
  `exit-zero-no-pdf` to the runner and `"success": True` with `output_pdf: None` to the path the
  MCP tools and the `_django` editor use — the false-success shape the June 2026 page-count
  incident asked us to close. The rule now lives once in `_compile/_verdict.py` (the artifact
  decides; the exit code only says how loud to be), both paths call it and spell none of it
  locally, and two guards assert that relationship rather than two implementations agreeing.
  Deliberate behaviour change: exit 0 with no PDF (or a zero-page husk) is a failure on the
  editor path too.

## [2.43.4] - 2026-09-17

### Fixed

- **2.43.3's wheel shipped 4 files where the source tree has 122 under
  `scitex_writer/scripts/` — the vendored-script self-heal was still ineffective on a wheel
  install.** `python -m build` builds the wheel FROM THE SDIST, the sdist `include` list never
  named `scripts/`, and the only members it kept were the READMEs (the pattern `"README.md"` is
  unanchored, so hatchling matches it at any depth). The wheel's `force-include` then found a
  source tree that had already been emptied, and no gate noticed because nothing about it breaks
  an import. The sdist now ships the anchored `"/scripts"`, and the release pipeline's post-build
  gate asserts the key file is a member of the built wheel before publish — so this fails the
  pipeline instead of the field. Verified end to end: `uv build --sdist` → unpack →
  `uv build --wheel` yields 662 files with 119 under `scitex_writer/scripts/` including
  `shell/modules/check_dependancy_commands.sh`.

## [2.43.3] - 2026-09-17

### Added

- **Writer works on a phone now (390x844), as one pane at a time.** Below 768px the shell
  stacks every pane vertically, which left the editor off screen behind the section nav and the
  compile controls unreachable; measured at 390 the app filled 318px of an 844px viewport
  (`height: 100%` inside an auto-height flex parent resolves to CONTENT height). Writer now
  declares its own phone layout inside `.writer-app`, state on `body[data-writer-mobile-pane]`,
  every rule inside `@media (max-width: 768px)`: an explicit **Files / Editor / PDF** switcher
  (taps, not swipes — a horizontal gesture over the editor races Monaco's selection), a bottom
  action bar with **Save / Log / Compile** at 44px above the hub dock and the iOS home bar, the
  Files pane showing the same sections as the desktop dropdown as 44px rows, fit-width PDF with
  the viewer gutter dropped at phone width, and a compact Monaco (no minimap/glyph
  margin/folding). Compile in the bar forwards to the one `CompileController`, so there is still
  a single compile path; Save takes the Ctrl+S path. Measured in chromium at 390x844:
  `scrollWidth == clientWidth == 390`, no page scroll, exactly one pane per state, no PDF canvas
  past the viewport; desktop at 1440 is unchanged. `mobile_layout: true` in the manifest.

- **A leaf header that states its own identity.** `writer/_app_header.html` is THE one writer
  header: the manifest `label` as the title, the LEAF package version (from the app manifest,
  read through `ScitexAppConfig.app_version` and pinned to `pyproject` by a test — never the
  host's version and never a comment), and the canonical
  `.stx-app-header__slot--project-selector` / `--actions` slots. A host that draws its own header
  includes the partial and sets `app_header_rendered=True`, so the page never carries two; the
  picker renders only when the host's `scitex_project_picker` tag library is installed, because
  `{% load %}`ing a library that is not there is a hard `TemplateSyntaxError`. Also emits
  `<meta name="scitex-app-version" content="writer@<version>">`.

- **Every compile now explains itself (`diagnostics`).** A table-driven LaTeX log analyser
  (`_compile/_diagnostics/`) reads the document `.log`, `.blg` and console output and returns
  each error/warning with `file`, `line` (mapped from the flattened `manuscript.tex` back to the
  `contents/*.tex` file the user edits), `message`, `context`, a `cause` from a closed set
  (undefined-control-sequence, missing-package, unicode-char-not-set-up, missing-file,
  bibtex-error, biber-error, citation-undefined, reference-undefined, runaway-argument,
  emergency-stop, overfull-only-warning, timeout, engine-not-found, unknown) and one actionable
  `hint`. Nothing matched still yields an `unknown` diagnostic with the last 30 meaningful log
  lines. `run_compile_script` (MCP and the `_django` editor) adds `diagnostics` in the
  `scitex_dev.status` shape (a Report with one Check per issue plus the exit StatusCode) to
  every outcome; existing fields are unchanged. The editor log panel renders the list (EN/JA)
  with file:line links that jump the editor, the hint, and a "Show full log" toggle; the status
  `log` now carries the console output plus the LaTeX log. `scitex-dev` floor raised to 0.48.0.

### Fixed

- **The wheel now ships its vendored scripts.** The self-heal refresh reads the INSTALLED
  package's `scripts/`, and the published 2.43.2 wheel carried none (measured: 0 files under
  `scitex_writer/scripts/`), so on a wheel install — the hub's pin and every user's install —
  `package_scripts_dir()` returned `None` and an existing workspace kept its stale vendored
  scripts forever, while only the editable dev container healed. `pyproject` now force-includes
  `scripts/` as `scitex_writer/scripts` (665 files in the wheel, 122 of them scripts), pinned by
  tests that tie the packaging destination to the FIRST path `package_scripts_dir()` looks for.
  `PROJECT_ROOT`, read by two of those now-shipped helpers and newly visible to audit §6a because
  the distribution grew, is declared in `[tool.scitex_dev] env_allowlist` rather than renamed
  here: it is an interface of scripts VENDORED into user workspaces, and renaming it needs its
  own compatibility story.

## [2.43.2] - 2026-09-14

### Fixed

- **Existing workspaces now self-heal their vendored scripts on the compile path.**
  The 2.43.1 refresh was wired only into `ensure_workspace`, but the `_django` editor compile
  path (`handle_compile -> _do_compile -> sw_compile.manuscript -> _compile_manuscript ->
  run_compile_script`) never calls `ensure_workspace` for an ALREADY-EXISTING workspace. So a
  workspace created before the fix kept its stale `check_dependancy_commands.sh` and refused on
  `Missing required tools: xlsx2csv, csv2latex` (2026-09-14 hub editor-v2 repro on v2.43.1 /
  f41666be). `run_compile_script` — the single choke point every compile flows through (MCP
  handlers AND the `_django` editor path) — now refreshes the workspace's vendored scripts from
  the installed package before the engine runs, so existing workspaces heal on the very compile
  that would have failed. Defensive (never blocks a compile); touches only `<ws>/scripts/...`,
  never `01_manuscript/`/`00_shared/`.

- **The refresh gate is now a content hash, not `__version__`.** The hub's editable dev container
  reports a stale `__version__` (2.43.0) even at current code, so a version marker could never
  detect a script that changed without a version bump. The sentinel is the sha256 of the key file
  (`check_dependancy_commands.sh`); a legacy version-string marker is treated as a mismatch
  (fires once, heals, re-stamps to the hash) — backward compatible.

### Added

- Regression: an existing workspace carrying the OLD check + a legacy version-marker self-heals to
  the package's `check_dependancy_commands.sh` hash through `run_compile_script`.


## [2.43.1] - 2026-09-14

### Fixed

- **The Django (hub-mounted) path now resolves the workspace at the single load point.**
  #389 fixed the `_mcp` compile entry, but the hub mounts the `_django` path whose project is
  loaded once in `get_or_create_project` — so `state.project_dir` was the raw PROJECT ROOT and
  every `_django` handler (`compile.sh`, `bib.py`, `scholar.py`, `core.py`) composed against the
  root, producing the 2.43.0 live failure `compile.sh not found at <root>/compile.sh`.
  Now `get_or_create_project` resolves the workspace before caching, so `state.project_dir` is
  the WORKSPACE whether the hub passes the ROOT or the legacy path passes the workspace. A bare
  directory raises the named `NotAWriterWorkspaceError` (mapped to a clean 400 in the view),
  and `remove_project` is consistent with the workspace cache key.

- **`compile.sh` no longer hard-fails on `xlsx2csv`/`csv2latex` for a table-less manuscript.**
  Those tools are only required when the manuscript actually contains xlsx/csv table sources
  (`01_manuscript/.../*.xlsx|xls|csv`). A default manuscript has none, so a fresh env missing
  the two pip tools no longer refuses every compile with
  `ERRO: Missing required tools: - xlsx2csv - csv2latex` (2026-09-14 hub live repro on
  develop 34c6c9fc: pdflatex/latexmk present, xlsx2csv/csv2latex absent, doc table-less).
  The same guard applies to `csv2latex`.

- **`compile.sh` dependency-check failures now land on STDERR.**
  The `ERRO: Missing required tools:` header and the per-tool install hints were going to stdout
  before, so `run_compile_script` captured `stderr_tail: null` and the API surfaced only
  `Compilation failed with exit code 1` — the cause was invisible in the UI. Both are now
  routed to stderr so the UI can show them.

### Added

- Load-point unit tests (`test_services.py`) and end-to-end `api/compile` tests (`test_views.py`)
  driving a ROOT `working_dir` (the hub's exact repro, no LaTeX, no mocks) plus the flat-workspace
  no-regression case.


## [2.43.0] - 2026-09-14

### Added
- **`workspace_layout.resolve_workspace(project_dir)` + `is_workspace(path)` + `NotAWriterWorkspaceError`** — the leaf-owned, tolerant PROJECT-ROOT→WORKSPACE resolver (scitex-hub leaf-v2 contract, 2026-09-14). A path that is a root maps to its `.scitex/writer`; a path that already is a workspace is used as-is; a non-writer directory raises a named error that names BOTH the path given and the workspace expected, instead of a bare `FileNotFoundError` downstream.

### Fixed
- **Compile from a project ROOT no longer fails.** The hub's leaf-v2 mount (`WorkingDirScopedView`) hands the writer the project root, but the compile handlers composed `root/00_shared/...` and `root/compile.sh` literally — so a root (which holds `.scitex/writer/`, not `00_shared/`) died with `FileNotFoundError` on the default/example project (PR #389, cards blocker #2). Each compile entry now maps the given path through `resolve_workspace(resolve_project_path(dir))`. The legacy hub path (which passes the workspace) is unaffected — no double-nest. `resolve_project_path` is unchanged: `clone_project`/`update_project` still take the raw root.


### Changed
- **CI adopts the canonical `ci.yml` caller, replacing the six hand-written per-workflow callers added earlier today.** Both shapes call the same org reusables; only one is the sanctioned shape. `main` already carried the canonical form — "the ONE per-repo shape", rendered by `scitex-dev ecosystem ci-template apply` per an operator decision of 2026-07-21 — while `develop` had my hand-rolled granular files. That divergence is what made the develop→main promotion PR unmergeable: three of the granular files were *deleted in main and modified in develop*, which no automatic merge can resolve.

  Generated by the tool rather than written by hand, because a generated file that someone hand-edits is exactly how per-repo drift returns. It deletes the five superseded granular workflows and preserves what is genuinely leaf-specific: `sdist-wheel-import` (which carries the container-recipe wheel gate) and `vendor-sphinx-html` (the leaf half of the docs split), both explicitly reported as kept.

  Required-status contexts are unchanged — `pytest-matrix / pytest-matrix-on-ubuntu-py3.{11,12,13}` on both branches, already compatible, so branch protection was read and not rewritten.

### Fixed
- **A release run on the wrong runner pool now says so, instead of dying at `mkdir: cannot create directory '/data': Permission denied`.** `.github/ci/exec-in-sif.sh` is Spartan-only — it binds `/data` and puts apptainer scratch inside it — but nothing checked that the GPFS root existed before using it. On a runner without it, `mkdir -p` walked up and tried to create `/data` at the filesystem root, producing a permission error at a path nobody had configured, on a run whose actual fault was "wrong pool".

  Measured during the v2.42.0 release: `CI_RUNS_ON` had been repointed from the Spartan pool to `scitex-org-cpu`, whose runners are healthy and carry a valid label but simply do not have that filesystem. It cost two failed releases to read, because the shim guard fired first for the same underlying reason and pointed at a stale path instead.

  The bind root is now checked before use and the error names the real cause and the remedy — including that a healthy runner from another pool will still fail, since the fault is the filesystem and not the machine. The scratch `mkdir` is checked too, so "root exists but is not writable" is a distinct message rather than the same one.

  Verified from both sides: the guard fires on a host without GPFS, and the root is present and the scratch writable on Spartan, so the working path is untouched.

## [2.42.0] - 2026-08-18

### Removed
- **The unprefixed `WRITER_WORKING_DIR` / `WRITER_DJANGO_SECRET` environment variables are retired.** The fleet convention is `SCITEX_WRITER_<X>`; both were read under a bare `WRITER_` name as well, "for one deprecation cycle" — a promise recorded only in a source comment and never announced here, so the cycle was never actually communicated to anyone. It is announced now, and ended in the same breath, which is the honest version of a deprecation nobody was told about.

  They are **retired, not ignored**. Setting a retired name without its `SCITEX_WRITER_` replacement raises at startup and names the replacement. A plain deletion would have left someone's launcher exporting `WRITER_WORKING_DIR` to a writer that starts cleanly and silently disregards the directory they asked for — a setting accepted and discarded, which is worse than either honouring it or refusing it. Exporting both is fine; that is what a migration in flight looks like.

### Changed
- **Six CI workflows became callers of the org-provided reusables instead of local re-implementations** (`auto-merge-to-develop`, `cla`, `import-smoke`, `pytest-matrix`, `quality-audit`, `rtd-sphinx-build`). A local copy does not track fixes made org-side — the `scitex-ci` runner-label defect was fixed centrally on 2026-08-15 and every copy in the fleet kept it.

  **This is also how `--new-only` leaves.** The replaced quality-audit body ran `audit-all --new-only --since "$AUDIT_BASE_REF" --no-version-check`: pre-existing findings grandfathered permanently and invisibly, and the "is the rule corpus current?" check skipped. Constitution §2 names that configuration as the worked example of a gate that cannot fail. The org reusable audits the whole tree with neither flag, so the leaf-CI consolidation and the dead-gate fix are one change rather than two.

  `docs` **split rather than exempted.** Writer's Sphinx workflow did two unrelated jobs: gate the build (what every repo does) and vendor the built HTML into `src/scitex_writer/_sphinx_html/` (unique to this leaf — no org workflow commits into a consumer's package tree). Only the second is genuinely local, so it moved to `vendor-sphinx-html.yml` and the first became a caller. Claiming an exemption for the whole file would have kept the shared half local too, which is the thing the rule exists to prevent.

  Two inputs are passed rather than defaulted, both to preserve existing behaviour: `cla` keeps writer's `owner_allowlist` (`bot*,ywatanabe1989,LLEmacs` — the org default omits `LLEmacs`), and `GH_PERSONAL_ACCESS_TOKEN` is mapped explicitly instead of `secrets: inherit`, which would forward `CLAUDE_CODE_CREDENTIALS_JSON` into a CLA action that has no business seeing it. `pytest-matrix` ships **no** `secrets:` block: writer holds no `CODECOV_TOKEN`, and an unset secret maps to empty, which fails the upload as "Token required because branch is protected" while the step still reports success.

  **Branch protection must move with this.** The reusable's checks are named `<caller job id> / <job name>`, so `develop` now sees `pytest-matrix / pytest-matrix-on-ubuntu-py3.NN` where it required the unprefixed `pytest-matrix-on-ubuntu-py3.NN`. This repo has already paid for that mistake once — 2.41.0 records protection naming contexts no check run ever produced, which made every PR unmergeable through the front door.

- **Two scitex-dev imports had been broken for an unknown length of time, and the gate above found them on its first honest run.** `scitex_dev.skills` and `scitex_dev.types` no longer exist — `list_skills`/`get_skill` moved to `scitex_dev.ecosystem`, and `RESULT_SCHEMA` is on the top-level package. Both call sites are repointed:
  - `_mcp/tools/skills.py` — the `writer_skills_list` and `writer_skills_get` MCP tools were dead against any current scitex-dev.
  - `_cli/mcp.py` — `scitex-writer mcp ... --json` raised on the import.

  Under the old `importorskip(<full path>)` these were reported as SKIPPED and the suite was green. This is exactly the failure class PS-140 describes, caught the first time the gate was allowed to fail.

  **And the error message was lying about the cause.** Both MCP tools wrapped the import in `except ImportError: "scitex-dev not installed"` — so once the symbol moved, they reported an absent package that was sitting right there, sending the reader to `pip show scitex-dev` and then off to debug something else. The handler now distinguishes absent from moved and names the remedy for each: install it, versus update the call site.

- **The cross-package import gate stops turning the failure it exists to catch into a skip** (PS-140). It called `pytest.importorskip(<full dotted path>)`, so a peer that renamed a submodule raised `ModuleNotFoundError`, was skipped, and reported green. It now skips on the ROOT package — a legitimately absent optional peer still skips — and hard-imports the full path, so a peer that is present must import at the exact path writer references.
### Fixed
- **`scitex-writer containers install texlive` was dead for every pip-installed user.** Measured 2026-08-18 against a real install:

  ```
  $ scitex-writer containers install texlive --dry-run
  Error: recipe not found: /opt/venv-sac/lib/python3.12/scripts/containers/texlive.def
  ```

  `_RECIPES_DIR` walked `__file__` up four levels to find `scripts/containers/` — arithmetic that describes the source checkout and nothing else. Installed, the four hops land on `.../python3.12/`, and the wheel packages `src/scitex_writer` only, so the recipes were never in the distribution at any path. The `.def` recipes now ship as package data at `src/scitex_writer/_cli/container_recipes/`, verified present in a built wheel.

  The verb worked perfectly for every developer and failed for every user, which is also why no test caught it: `pytest-matrix` installs with `pip install -e .`, so its tests resolved the checkout, where the old path was valid — a gate that could not fail. The `sdist-wheel-import` workflow now resolves every registered recipe from a wheel installed into a clean venv, which is the only place the question can be asked honestly.

  A missing recipe also no longer reads as a local misconfiguration. It is package data, so its absence means the distribution is incomplete; the error says that and points at reinstalling, instead of naming a directory the user might try to create.
### Changed
- **Writer declares its shell panes through scitex-ui's API instead of styling scitex-ui's DOM.** `_django/views.py` now calls `shell_context("Writer", panes={"ai": "unused", "files": "unused", "viewer": "unused"})`, and the nine lines of `body:has(.writer-app) .workspace-three-col > .ws-ai-pane { display: none }` are deleted from `editor.css`.

  Those selectors named scitex-ui's *private* class names — free for them to rename, breaking writer silently and invisibly to both sides. Two of the five were already wrong: `.ws-apps-pane` is emitted by nothing, and the pane spelled `.ws-worktree-pane` is keyed `files` in the API, so inferring the key from the class would have failed. scitex-ui is now deleting the legacy `.workspace-three-col` architecture outright rather than deprecating it, so after their change those names cease to exist rather than changing meaning; the declaration makes their change a no-op here.

  `"unused"` everywhere, with **no `SCITEX_APP_MODE` gate**, on scitex-hub's own answer: hub does not embed writer's `_django` at all — it ships its own writer app, its own stylesheet, its own `.writer-app-container`. The deleted CSS comment claiming "cloud deployments override this" described a coupling that never existed, and a per-mode gate would have been built to satisfy an override that was not there.

  Verified by rendering both pages, not by reading the diff: all three panes come back carrying `ws-pane-unused`, the module pane is untouched, and the `(standalone)` tab marker survives — `shell_context` sets `app_label` from the tool name, so writer's own label is merged back on top rather than the helper's dict being taken wholesale.

  The `scitex-ui` floor rises to `>=0.8.0`, where `panes` arrived. That ordering is load-bearing: on an older shell the argument is accepted and ignored, so with the CSS already deleted writer would render three empty panes with no error anywhere.
### Added
- **`scitex_writer.workspace_layout` — writer's project layout is now published, not private.** A writer project has two roots: the project directory the user names, and the workspace at `<project>/.scitex/writer/` where writer actually keeps `scripts/`, `config/` and `01_manuscript/`. Writer had never exported that fact, so a downstream caller had no choice but to spell the path out by hand — and got it wrong. Measured in production 2026-08-17, full compilation was dead for every user with `bash: /workspace/scripts/shell/compile_manuscript.sh: No such file or directory`; the script existed, one hidden segment down. The new module exports `WORKSPACE_RELPATH`, `SHELL_SCRIPTS_RELPATH`, `COMPILE_SCRIPT_RELPATHS`, `workspace_dir()` and `compile_script_relpath()`, so the layout has exactly one statement of itself.

  Deliberately, nothing here guesses which root it was handed: `workspace_dir()` always appends the segment. The scitex-writer repository is itself a workspace that *also* contains a `.scitex/writer/` directory, so no heuristic can tell the two roots apart from a path alone, and one that appeared to would be wrong precisely where it was trusted.

### Fixed
- **A missing compile script now says which root it was resolved against.** `run_compile` reported only `Compilation script not found: <path>`, which reads as a missing file when the actual cause is almost always a project root supplied where a workspace was expected — the same confusion above, and invisible from the path alone. The error now names the relative path, the base directory it was joined to, the workspace one segment down, and `ensure_workspace()` as the remedy. An unknown `doc_type` is also reported as such instead of falling through the not-found branch.

### Changed
- `_compile/_runner.py` no longer spells `scripts/shell/compile_<doc_type>.sh` out three times; it composes the published relpath. Behaviour is unchanged — the function still resolves against the workspace it is given — and 27 new drift guards in `tests/scitex_writer/test_workspace_layout.py` fail if the published layout ever stops agreeing with `ensure_workspace()`, with the scripts that exist in this repository, or with the runner.

## [2.41.0] - 2026-07-22

### Added
- **The post-compile gate now verifies that the signature footer and claim marks actually rendered** — the last two deficiency classes from the 2026-06-30 incident (a PDF shipped with no figures, no signature, no clew marks; exit 0, one stdout WARN). The gate had covered figures only. Both new checks read the OUTPUT (`pdftotext`) rather than trusting the input or the log:
  - *Signature*: the injector marks its work with a sentinel comment in the compiled `.tex`; sentinel present + "Compiled by SciTeX Writer" absent from the PDF text fails the build — the colophon was inlined but never rendered. Sentinel absent means the opt-in feature is off, and there is nothing to verify.
  - *Claim marks*: a literal `[claim:<id>]` in the rendered text (an undefined `\vclaim`'s typeset fallback) fails the build, naming the ids — the output-level backstop behind the `.tex`-level reconciliation (#344), which holds even when that check was skipped or wrong.

  Poppler-absent degrades to a WARN-skip on both, matching the existing `pdfimages` contract: never a silent pass claim, never a false fail on a bare container. A page-count assertion was deliberately NOT added: there is no source of truth for the expectation, and a gate that fails on correct input trains people to ignore it. (#359)

### Fixed
- **`pip install scitex-writer[all]` silently under-installed the public `dev`/`docs` extras** (PS-221 §3, enforced by scitex-dev v0.34.0's upgraded audit). `[all]` now self-references `scitex-writer[dev]` + `scitex-writer[docs]` — the spec's canonical shape — keeping each extra the single source of truth. An underscore rename (`_dev`/`_docs`) was tried first and reverted: PS-210 §2 requires a public `[dev]` whose install runs the full test suite, so the two rules together pin the self-reference shape. (#359)
- **Every PR into `develop` was permanently unmergeable**: branch protection required status contexts named `pytest-matrix / pytest-matrix-on-ubuntu-py3.<N>` — names no check run ever produces (verified against the check-runs API; real names carry no workflow prefix). The protection now names the real contexts, so merges go through the front door instead of needing `--admin`. (repo settings, no code change)

## [2.40.0] - 2026-07-17

### Fixed
- **Two claim IDs differing only in punctuation silently rendered the WRONG VALUE into the manuscript.** LaTeX macro names are built by stripping every non-alphanumeric character from the claim ID, so `group-a-effect` and `group_a_effect` both become `groupaeffect` — the same macro. The renderer emits one `\@namedef` per claim, and `\@namedef` is `\def`: the second definition silently replaces the first, and *both* `\vclaim` calls then expand to the last claim's value.

  Reproduced against the real renderer:

  ```
  render_claims success: True
  \@namedef for v@claim@groupaeffect@nature: 2 definitions
      defines value -> 111
      defines value -> 999
  ```

  So `\vclaim{group-a-effect}` printed **999** — the other claim's value — into the PDF, with no warning, from a renderer reporting success. This is the most severe member of the silent-wrong-answer family the last two releases addressed: not a wrong version string in metadata, but **a wrong number in a published scientific paper**.

  `render_claims` now refuses before writing anything, naming every colliding ID, the shared macro, what is at stake, and the remedy. Two distinct claims sharing a macro is always a defect — there is no legitimate collision — so it is a hard refusal rather than a warning. The compile already fails loud on a failed claim render, so a collision now blocks the build and no `claims_rendered.tex` is emitted (verified at the real entry point, not just in a unit test).

## [2.39.0] - 2026-07-17

### Fixed
- **The vendored engine tree carried a second, lying answer to "what version is this?".** A project is scaffolded by copying the template repo, which brings the engine's `CHANGELOG.md` along. That file is in no sync list (`_constants.py` refreshes only `scripts/`, `compile.sh`, and a few named engine paths), so it freezes at the version the project was created on while everything around it keeps updating — and the gap widens with every release.

  Harmless debris, except that it **names a version**, so it reads as authoritative. Measured in a real consumer's tree: `00_shared/.scitex-writer-vendored-version` said **2.24.7** while `CHANGELOG.md`'s top entry said **2.9.0** — fifteen minor versions apart, in the same directory. On 2026-07-14 that fossil convinced a reader to report the engine four months stale to the whole fleet. Same family as 2.38.0's provenance stamp: a marker describing an *install event*, not the code.

  The vendored copy is now replaced by a pointer to the engine's real changelog and to the vendored-version stamp, rather than synced — the engine's changelog already has an authoritative home, and copying it into every paper repo would give one fact two places to live.

  Identification is by **content, never path**: `project_path` is normally the vendored engine tree, but in a directly-scaffolded layout a `CHANGELOG.md` there could be the author's own, and `PRESERVED_PATHS` does not cover it. Only a file positively recognisable as the engine's changelog is touched; anything else is left byte-identical. `dry_run` touches nothing, and the outcome is reported (`fossil_changelog_neutralised`), never silent.

## [2.38.0] - 2026-07-17

### Fixed
- **The compile stamped a version it could not establish into the PDF's provenance metadata.** `_inject_version_stamp` wrote `scitex_writer.__version__` into `\ScitexWriterVersion` and `pdfcreator`, and `__version__` resolves through `importlib.metadata.version()`. When an environment holds more than one scitex-writer distribution, that call picks one by directory scan order and returns it with no sign the question was ambiguous — a confident answer to an unanswerable question.

  Measured in a live container: a `2.26.1` and a `2.37.0` dist-info side by side, `version()` answering **2.26.1** while **2.37.0** code was actually running (confirmed by probing for `_source_check`, a 2.33.0+ symbol). Every PDF compiled there would have asserted it was built by v2.26.1. Unlike a wrong log line, that falsehood is **durable**: it ships inside the published manuscript, survives the environment being repaired, and no later reader can detect it from the PDF alone.

  The stamp was also wrapped in `except Exception: pass` ("never block compilation due to version stamp"), so a stamp that never got written was indistinguishable from a clean compile — two silent failures stacked, one writing the wrong version and one hiding writing nothing.

  New `_version_truth.py` refuses rather than guesses: when two or more installed distributions claim the name, it raises, naming every candidate and the repair command. Duplicate dist-info that *agree* are not ambiguous and do not block; an empty install set is legitimate (source-tree runs fall back to `pyproject.toml`). `_inject_version_stamp` now fails loud, matching `_render_claims` directly above it, which already refuses for the same reason ("compiling now would ship a stale claims_rendered.tex"). Import origin deliberately does **not** enter the stamp — it would bake local filesystem paths into published PDF metadata; it verifies the version, it does not appear in the artifact.

## [2.37.0] - 2026-07-14

### Added
- **A clew COVERAGE gate: the claims the manuscript renders must be the claims clew has grounded.** Its sibling `check_clew_verify` delegates to `clew verify`, which reports a verdict over *clew's store* — so it can pass having checked a claim set **disjoint** from what the PDF renders, a green provenance gate certifying a paper it never inspected. On a real manuscript, clew's store had 1 claim, the manuscript rendered 83, the intersection was 0, and the gate said `"0/1 verified"`. That reads like one near-miss; it means "I have never seen your manuscript."

  New `check_clew_completeness.py` (wired into the provenance-check pass after `check_clew_verify`) computes the manuscript claim set — the raw `\vclaim{...}` arguments plus the `00_shared/claims.json` keys, joined on the **raw `claim_id`** (clew's identity key, no transform, agreed with scitex-clew) — and hands it to `clew gate-completeness` as an identity submission. Claims the manuscript renders but clew has not grounded are the coverage gap it hard-fails on; grounded-but-uncited claims are advisory. CLI-only, reusing `check_clew_verify`'s severity/research helpers so the two gates cannot drift.

  Validated on paper-scitex-clew: `coverage 0/83 (0%)`, exit 1 — where the old gate said `"0/1 verified"`. It resolves clew's **canonical** DB by walking up to `<repo>/.scitex/clew` rather than trusting the vendored subdir, after an earlier draft pointed at a nested stale DB and reported the wrong denominator (a coverage gate reconciling against the wrong store is the very failure it exists to catch).

## [2.36.0] - 2026-07-14

### Added
- **An undefined `\vclaim{id}` now hard-fails the compile, the same way an undefined `\cite` does.** `\vclaim{id}` looks up a macro named from `_sanitize_id(id)`; when it is undefined the fallback **silently prints `[claim:id]`** into the PDF. So a headline number a paragraph cites renders as a literal `[claim:x]` placeholder and nothing fails — the exact opposite of how the toolchain treats a missing `\cite` key, in the one citation class whose whole purpose is binding prose to computational evidence.

  `check_claim_citations.py` (new compile stage, wired into `check_project.sh` right after the reference check) scans source `.tex` for `\vclaim{id}`, reconciles against the claims defined in `00_shared/claims.json`, and hard-fails any undefined id. Same `off`/`warn`/`error` severity model as `check_references`.

  Found by paper-scitex-clew running it against a real manuscript, where 4 abstract headline numbers had shipped through human review as `[claim:...]` placeholders. Validated against that same manuscript: the check caught 7 undefined ids and passed the 27 registered ones — a split a broken matcher could not produce. The id matching imports the renderer's own `_sanitize_id`, so it agrees with what LaTeX actually resolves (e.g. an underscored `\vclaim{a_b}` resolving to a claim keyed with other punctuation but the same sanitized form); that behaviour is mutation-verified in the tests.

## [2.35.0] - 2026-07-14

### Changed
- **Clew owns its own manuscript hints; writer stops synthesising them.** scitex-clew 0.18.0 ships `export_manuscript_hints` (verified from the published wheel, and confirmed installable on the PyPI simple index — the JSON API lags). Writer used to read clew's ledger directly and emit `scitex-clew`-labelled hints as an interim stand-in. It no longer does: `WRITER_SOURCES` drops `"scitex-clew"`, because merge-by-source *replaces* the sources a producer claims — so writer continuing to claim it would clobber clew's real entries on every compile.

  **The dangerous half is the silent one.** Dropping the interim producer would make projects pinned to an *older* clew simply lose their provenance hints — the pane goes quiet, with nothing to say why. That silent disappearance is exactly the failure this feed exists to surface. So writer now emits a **warning under its own `scitex-writer` source** when clew is installed but predates 0.18.0, naming the version and handing back `uv pip install -U scitex-clew`. Clew being *absent* stays silent — an optional peer with nothing to say is an honest nothing, not a missing something.

  `hints_from_claims` is retired (its docstring now says so, loudly — re-wiring it would clobber clew's entries) but not yet deleted; its tests still document the severity mapping. Removal is tracked separately.

## [2.34.0] - 2026-07-14

### Fixed
- **A pointer to a file that is not there is NOT provenance.** `has_provenance` was `bool(session_id or output_file)` — true for *any non-empty string*. So a claim whose output was deleted, renamed, or never written still announced "this claim has provenance". paper-scitex-clew found it by dogfooding a real manuscript: **24 of 49 claims recorded an `output_file` that does not exist on disk, and all 24 reported `has_provenance=True`.** A confident wrong answer about the science, which is worse than an admitted gap — a gap gets investigated, a lie does not.

  Measured on that manuscript, the pane claimed provenance for **49 of 49**. The truth is **27**, with **24 dangling**. The 24 independently matches paper-scitex-clew's own count, reached by different code.

  `provenance_error` now names the dangling path, so a broken claim cannot pass as a bare gap, and `output_file_exists` distinguishes *unknown* (no pointer recorded) from *missing* (pointer recorded, file absent) — different facts that must not be collapsed.

  **The path resolution is the load-bearing part**, and the first draft of this fix got it wrong in the opposite direction: a vendored project keeps the engine at `<repo>/.scitex/writer` while the pipeline's data stays at the **repo root**, so a relative `data/x/summary.json` resolves only from the root. Checking just the project dir found **0 of 49** and would have declared every claim broken — the same lie, inverted, shipped as a correctness fix. It was caught only by running against the real manuscript rather than a synthetic fixture. Paths now resolve against the project dir, the vendored repo root, and the git root.

### Changed
- **ADR 0001 §4: the grounding verdict is a `Dict`, not an importable `GroundingVerdict`.** The ADR named a type scitex-clew does not export, so a reader following the contract would write `from scitex_clew import GroundingVerdict` and get an `ImportError`. A contract that names a type nobody ships is the same defect as calling a function with a keyword it does not have — the bug that made the claims pane verify zero claims in 2.30.2. Corrected after verifying Clew's real surface by import.

## [2.33.0] - 2026-07-14

### Fixed
- **The claims pane verified ZERO claims. Not some — all of them.** Writer called `verify_chain(target_file=...)` and `verify_chain(session_id=...)`. Clew's `verify_chain` takes a single positional `target` and has *neither* keyword, so **every** call raised `TypeError`. The exception was logged at **debug** and returned as a per-claim state of `"ERROR"` — so the pane told a researcher "this claim could not be verified" when the truth was "writer called Clew wrong". A wiring bug wearing the costume of a data problem. It shipped in 2.30.2 and had never once been run against a real Clew; **paper-scitex-clew found it in a real manuscript, where all 40 claims came back `ERROR`.**

  It now uses Clew's own per-claim entry point, `verify_claim(claim_id)` — which exists for exactly this, and which writer was reimplementing badly — and carries Clew's `details` through, so the pane can say *why* a claim failed rather than only that it did. A `session_id` alone is reported as `UNVERIFIABLE_NO_TARGET`: neither entry point accepts one, so claiming a verification we never performed was a second lie hiding under the first. A `TypeError` is now **re-raised**, never reported as a claim state — it is our call being wrong, not a fact about the claim.

  Also removes `claim.py`'s `except Exception: pass`, which left `clew_available=True` beside a silently empty DAG.

- **`update-project` refuses to vendor a stale engine and call it success.** It vendors from the **installed** scitex-writer, so an agent running an old version would quietly copy an old engine into their project and be told it worked — "fixing" staleness with staleness. Both neurovista and paper-scitex-clew were sent to run it with 2.29.0 installed while 2.32.1 was current; paper-scitex-clew caught it by hand and asked for the guard.

  When the source can be **proven** outdated it now refuses and hands back the command that works (`uv pip install -U 'scitex-writer[all]'`). When PyPI is unreachable it proceeds but **says the check did not happen** — `is_outdated` is `None`, never `False`. Silence must not read as "you are current". `--allow-outdated` overrides; an explicit `--branch`/`--tag` is a deliberate choice and is not second-guessed. Version comparison is numeric, because `"2.9.0" < "2.32.1"` is `False` as strings.

## [2.32.1] - 2026-07-14

### Fixed
- **The editor no longer says "scitex-app is not installed" when scitex-app IS installed.** The guard around `scitex_app.embed` catches two different failures — the package being absent, and the package being present but older than 0.4.0, the release that added `.embed` — and reported the first for both.

  Found by running the real entry point against a real environment that had **scitex-app 0.2.11** sitting right there. The remedy it offers (`uv pip install 'scitex-writer[all]'`) happens to fix either case, which is exactly why this survived: the message *worked*, so nobody checked whether it was *true*. But a user who reads "not installed", runs `pip show scitex-app`, and finds the package present concludes the message is lying and goes to debug something else. A wrong diagnosis costs more than a missing one. It now names the installed version and the version required.

## [2.32.0] - 2026-07-14

### Changed
- **Shell completion is imported from the public `scitex_dev.cli`, and the import is no longer guarded.** It reached into `scitex_dev._cli._completion` — a peer's *private* module, which that peer is free to move without warning. The public name is the promise, and `attach_shell_completion` is in `scitex_dev.cli.__all__` behind a deliberate lazy re-export, so there was never a reason to reach past it.

  The `try/except ImportError` around it is gone too. scitex-dev is a **hard** dependency of scitex-writer, not an optional one: if it cannot be imported, the install is broken and the right outcome is a loud `ImportError` naming the real cause. The guard turned that into a writer with silently missing completion leaves — a degraded CLI presented as a working one, which is the same defect as an extra that installs nothing. Raises the floor to `scitex-dev>=0.30.0`, the first release exposing the public re-export.

## [2.31.0] - 2026-07-13

### Changed
- **BREAKING: extras are ALL OR NOTHING.** The `editor`, `desktop` and `scholar` extras are removed; use `[all]`. There is no compatibility shim — this was an explicit call (near-zero users; fix it now rather than carry the wart).

  Fine-grained extras asked users to predict at install time which features they would later want, and writer got that wrong in the worst possible way: **`editor` was declared EMPTY (`editor = []`)** and scitex-app appeared in no dependency list anywhere — while `_server.py`, `apps.py` and the CLI all told anyone missing scitex-app to run `pip install scitex-writer[editor]`. **That remedy installed NOTHING.** The user ran the fix we handed them, stayed exactly as broken, and the editor kept serving without the workspace shell — while confidently naming the cure. An install instruction that resolves to a no-op is worse than no instruction, because the user believes they have already tried it.

  `[all]` now genuinely provides `pywebview` + `scitex-app>=0.4.0` + `scitex-scholar>=1.5.2`. The scitex-app floor is the first release exposing the public `scitex_app.embed` module; below it the import falls through the guard and the editor degrades. Every message, doc, skill, README — and the GUI Dockerfile, which was installing a retired extra — now names `[all]`. Tests read the real `pyproject.toml` and pin the contract: no extra may be empty, retired names stay gone, `[all]` must provide every feature module, and nothing may tell a user to install an extra that does not exist.

- **The browser tab leads with the brand: `SciTeX Writer`.** Four SciTeX tools open side by side showed four conventions — a version number in one title, a missing favicon, a rogue icon, and writer's `Writer — SciTeX`, the only one with the words backwards. The `(standalone)` marker stays: it is deliberate, since scitex-hub reads the same `SCITEX_APP_MODE` setting so the tab alone distinguishes hub-embedded from standalone.

- **Imports moved to the public `scitex_app.embed` surface** (from the private `_standalone` / `_django` paths).

### Fixed
- **`gui serve --force` now actually forces.** It refused when the port was held by *our own orphaned editor* — one that died without clearing its state file, so `status()` could not see it and `--force`, which only stopped the editor recorded in that file, did nothing. It then printed remedies that ignore `--force` entirely. A flag that names the fix and does not perform it is the same defect as an install hint that installs nothing. It now reclaims a holder it can **prove** is ours, decided from the process's **argv** rather than its name (a `comm` of `python` says nothing; the argv names the module). A process that is not ours is still never touched, and `--force` is only *offered* in a hint when it would actually work.

- **`port_holder` no longer blames the wrong party.** It reported "a process owned by another user" when the real answer was "this `/proc` will not let us look" — our own agent containers deny `/proc/<pid>/fd` even for our own uid. A confident wrong answer is precisely what this module exists to prevent; it now says so plainly.

- **`apps.py` no longer swaps its base class in silence.** Falling back to a plain Django `AppConfig` means losing the workspace shell — a real downgrade that left the editor looking installed and behaving differently, with nothing to explain why. It warns now.

## [2.30.2] - 2026-07-13

### Fixed
- **The live-paper viewer reported `NO_PROVENANCE` for every claim — including claims that had provenance and would have verified.** `list_claims` computed `has_provenance` from a claim's `session_id` / `output_file` and then DROPPED both fields from the projection it returned. `_claim_verification_state` verifies a claim by handing those pointers to `scitex_clew.verify_chain`; with nothing to hand it, it took its `if not (output_file or session_id)` branch every time and `verify_chain` was never reached for any claim. No exception, no log line — a confident wrong answer, the same shape as the port slide and the silent editor downgrade. The projection now carries `session_id` and `output_file`; the boolean stays for callers that only want the flag. (Recovered from a `rescue: pre-stop autosave` on an abandoned worktree branch that never got a PR — that draft patched the viewer to re-read `claims.json` behind `list_claims`' back and swallowed the reread in a bare `except Exception`, so it was rewritten to fix the source instead.)

## [2.30.1] - 2026-07-13

Follow-up to 2.30.0, from the operator using it: when the port collides, the error should tell you what to type.

### Added
- **`gui serve --force`** stops a previous editor **of ours** and takes the port back. It deliberately does **not** kill a process it does not own — that could be the operator's database — so for a foreign holder it prints the `kill` command and lets a human decide. For the same reason `--force` is not offered as a remedy when the holder is foreign: it would not work there, and a hint that does not work is the bug being fixed.

### Fixed
- **The "Held by:" hint silently disappeared in exactly the environment that needs it.** It shelled out to `ss`, which is not installed in a minimal container — so a port collision printed a bare "port in use" with nothing to act on, and the tool looked like it simply had nothing to say. `_gui_runtime.port_holder()` now reads `/proc/net/tcp` and `/proc/<pid>/fd` directly: no external tool, and it reports only processes the caller can actually see (an inode it cannot map to a pid is reported as another user's process rather than guessed at).

- **The remedies were prose, not commands.** Both refusals now print paste-ready lines — the port to retry on, and `kill <pid>` naming the actual holder — instead of describing what you might do.

## [2.30.0] - 2026-07-13

A sweep of one bug family: **a degraded outcome presented as a success.** A broken bibliography that still produced a PDF exited 0 under a green banner; a taken port slid quietly to the next one; a broken Django app downgraded the editor to a shell-less server without saying so. Each now either succeeds honestly or fails loud.

### Changed
- **The editor GUI binds one fixed port — 31298 — or fails.** `gui serve` used to call `_find_available_port()` and quietly bind the next free port when its own was taken, so a second launch left a stack of duplicate editors on drifting ports and no way to tell which one the browser had reached. It now binds exactly the requested port and refuses to start otherwise, naming the port, the process holding it, and the two remedies (`--port <other>`, or `scitex-writer gui stop -y`). Two guards, because they catch different things: the runtime state file catches *our own* server already running (a live pid makes the second `gui serve` refuse and print the running URL and pid instead of starting a rival), and the bind check catches an **orphan or a foreign process** holding the port. Stale state from a dead pid self-heals and serving proceeds. `31298` is writer's slot in the fleet-wide `3129X` scheme; the old `5050`/`5052`/`5057` defaults collided with figrecipe and are retired.

- **`scitex-scholar>=1.5.2`** is now the floor: it requires a real identifier before calling a citation verified, instead of accepting a lucky title match.

### Fixed
- **The editor no longer downgrades itself silently.** `_django/_server.run()` wrapped `django.setup()`, the `migrate` call, and the optional `scitex_app` import in a single `try/except ImportError: pass`. An ImportError from a broken app in `INSTALLED_APPS` was swallowed exactly like a missing optional dependency, and the editor came up as a bare runserver with no workspace shell — silently. The guard now covers only the optional import and announces the downgrade; `django.setup()` and `migrate` run unguarded, so their errors propagate.

- **A non-fatal bibtex error no longer destroys a perfectly good PDF.** One auto-generated scholar stub entry duplicated across two `.bib` files made bibtex report `Repeated entry`, `latexmk` exit 12 — and the compile script then ABORTED and DELETED a valid, complete 25-page manuscript PDF. The PDF stage now distinguishes the two things a non-zero engine exit can mean: **produced a PDF** (pdfTeX wrote `Output written on ... (N pages)` and the file exists with pages > 0) is PROMOTED to the output location with a loud warning; **produced nothing** (no PDF, or a zero-page husk) still FAILS LOUD exactly as before. A promoted-but-warned run is **not** reported as a clean pass: the compile scripts print a yellow `Compilation Complete — WITH WARNINGS` banner and exit **3** (a new, distinct code), and `run_compile()` returns `success=True, exit_code=3` with the warning at the head of `warnings[]` — after independently re-verifying pages > 0 in Python, so a shell claiming exit 3 without an artifact can never become a silent success.

- **Duplicate cite keys are de-duplicated before bibtex ever sees them.** `merge_bibliographies` now (a) runs even when `bibliography.bib` is the only `.bib` file — it used to be skipped entirely in that case, so a duplicate key *inside* it went straight to bibtex — and (b) merges `bibliography.bib` as an INPUT (`--include-output`) instead of regenerating it from the other `.bib` files, which silently DESTROYED every entry that lived only in `bibliography.bib`. Precedence is explicit: **a real entry beats a stub.** A stub is identified by scholar's own stamps (`note` = `Auto-generated stub`, `journal` = `Pending scitex-scholar metadata lookup`), imported from `check_citations.py` so there is one definition, not two. The real entry is the base; the stub may only fill fields the real entry lacks and never donates its stamps (previously "longest value wins" let a stub's 39-character `Pending ...` journal overwrite a real `Nature`). Two stubs merge normally and stay stamped, so the citation gate still catches them.

- **The bibliography merge test suite was silently skipping — all 55 tests.** `ROOT_DIR` was off by one (`tests/`, not the repo root), so `scripts/python` never landed on `sys.path`, the import raised `ImportError`, and a bare `except ImportError` turned the whole file into a skip. It is now imported at module scope: a real breakage FAILS instead of skipping.

## [2.29.0] - 2026-07-12

### Added
- **Citation-trustworthiness check.** Beyond "does the `\cite` key exist in the `.bib`", each citation is now resolved against CrossRef/OpenAlex/ArXiv/SemanticScholar (via `scitex-scholar`) and classified: a fabricated paper is flagged as **hallucinated**, an unresolvable one as **unverified**. Runs on the shared severity framework (`citation_trust`, default `warn` — a network-dependent check must not block a compile by default; override with `SCITEX_WRITER_CITATION_TRUST` or `config.yaml`). Surfaces as `scitex-writer check-citation-trust`, `checks.citation_trust()`, and in the pre-compile provenance stage. Verdicts are cached per cite-key + bib-entry hash, so an edited entry re-verifies but a hundred-citation manuscript does not re-hammer the network on every compile.

  **It never silently passes.** If `scitex-scholar` is absent, the network is down, or the resolver errors, the check says so loudly and reports *zero* passes — an un-runnable check is reported as un-runnable, never as "all good".

  **Scope limit, stated plainly:** a green result means *the citation resolves to a real source whose title and authors match*. It does **not** mean the paper is un-retracted or the venue is reputable — neither is checked. Do not read it as such.

### Changed
- Requires `scitex-scholar>=1.5.0` for the `scholar` extra. Earlier versions could **never** return a `verified` verdict for any citation (an upstream metadata-shape bug, found and fixed while building this check), so every citation — including correct ones — silently degraded to "unverified".

### Known gaps
- **arXiv DOIs (`10.48550/arXiv.*`) do not yet verify** — a correctly-cited arXiv paper currently classifies as `unverified`, so on ML/CS manuscripts the check is noisy where it is most needed. Fix is in flight upstream in `scitex-scholar`.

## [2.28.1] - 2026-07-12

**Upgrade from 2.28.0 and run `scitex-writer update-project`** — without it, 2.28.0's advertised engine fixes do not take effect.

### Fixed
- **The 2.28.0 engine fixes never reached a real compile.** `compile-manuscript` runs the vendored `scripts/shell/compile_manuscript.sh`, which still invoked `modules/process_{figures,tables,diff,archive}.sh` — so the pure-Python pipelines were reachable only through `tables render` / `figures render` / `compile diff` / `compile archive`, which nothing on the compile path calls. Every 2.28.0 user still got backend-dependent math escaping, multi-panel figures shipped as panel-a, no-op cropping, and diff-against-self. All three compile scripts (manuscript / supplementary / revision) now delegate those four stages to the installed Python engine through the new `modules/run_python_pipeline.sh` launcher, which FAILS LOUD (with a `pip install -U scitex-writer` hint) rather than falling back to the shell. Consumer projects pick this up with `scitex-writer update-project`.

### Changed
- A failing diff stage no longer aborts the compile: the Python diff engine refuses to diff a version against itself, so on a project with no previous version the stage now reports the refusal loudly and the manuscript PDF still ships.
- `modules/process_{figures,tables,diff,archive}.sh` are now DEAD (nothing invokes them) but are kept in the tree for one release cycle; they are marked SUPERSEDED in their headers.

## [2.28.0] - 2026-07-12

The compile engine is now **pure Python**. All five shell modules were ported, each verified by *real* `pdflatex`/`latexmk` compiles rather than by inspection. The port surfaced four bugs that had been failing **silently** — every one of them survived because the shell's own tests asserted nothing (one test file printed `TODO` and passed).

### Fixed
- **Tables shipped different output depending on the machine.** The shell picked among four CSV→LaTeX backends (`csv2latex` binary, pandas, bare Python, AWK) by probing the host, but the whole-cell verbatim passthrough existed only in the pandas branch — so on a machine with `csv2latex` installed, an authored `$p<0.001$` was silently escaped. Collapsed to one pandas backend, making the loss structurally impossible. (#296)
- **A cell mixing prose and math silently ate the row.** `5% ($p<0.05$)` is verbatim (it holds `$`), so its `%` passed through bare — and a bare `%` comments out the rest of the LaTeX row, swallowing the row terminator and the next row with it. `%` and `&` are now escaped inside verbatim cells; math characters still pass through. (#297)
- **Multi-panel figures shipped as their first panel — and logged success.** `copy_composed_jpg_files` copied panel *a* as the "composite" under a `# For now, just copy the first panel as placeholder` comment, then printed `Created composed figure`. The real tiler scanned a directory that never holds panels. Panels are now genuinely tiled with Pillow. (#298)
- **Figure cropping silently did nothing.** The shell's `magick`/`convert`/`mogrify` cascade fell through every rung when ImageMagick was absent, with no error. Replaced by Pillow. (#298)
- **The version diff could be taken against itself.** With no previous version in git history the shell diffed the manuscript against its own current text, shipping an unmarked PDF indistinguishable from "nothing changed since the last version". Now a loud, actionable error. (#299)

### Added
- **Pure-Python engine pipelines** with fail-loud result dataclasses, exposed on all three surfaces (Python API / CLI / MCP): tables (#296), figures (#298), diff + archive (#299). Missing binaries (LibreOffice, `mmdc`, `latexdiff`) now fail with install hints instead of leaving an output silently missing.
- `compile diff` / `compile archive` CLI leaves, with matching `writer_compile_diff` / `writer_compile_archive` MCP tools.

### Removed
- Dead shell paths, refused rather than ported: an optimisation stage that invoked a script which does not exist (so it never ran), an unreachable git-identifier branch, and a dead panel-tiling checker.

## [2.27.0] - 2026-07-11

### Added
- **PDF annotation bridge (editor ↔ backend).** Annotations drawn on the PDF pane (pen strokes, rects, comments) now POST to the backend persist+notify rail, so agents can consume spatial feedback ("here, this spot") from the reviewer (ADR 0001). (#286)
- **`gui` command group** per the fleet CLI canon: `gui open` (auto-starts a detached server, then opens the browser), `gui serve` (foreground), `gui status`, `gui stop` (`--dry-run`/`--yes`, refuse-without-yes). Server state persists at `<scope>/.scitex/writer/runtime/gui.json` with stale-state self-heal, so status/stop work from any shell. (#287)
- **`list-engines` verb** — Python port of the LaTeX engine detection (tectonic / latexmk / 3-pass). (#285)

### Changed
- `launch-gui` is deprecated (hidden warn-forward alias for one cycle); use `gui open`.

### Fixed
- **clew provenance wording fails loud when missing** instead of being invented. (#283)

## [2.26.1] - 2026-07-08

### Fixed
- **Broken wheels 2.18.0–2.26.0: `import scitex_writer.writer` failed on clean installs.** The sdist `exclude` pattern `"config"` was unanchored, so hatchling (gitignore semantics) also dropped `src/scitex_writer/_dataclasses/config/` — every published wheel since 2.18.0 shipped without `WriterConfig`, raising `ModuleNotFoundError` on a fresh `pip install`. Anchored all `exclude` patterns to the repo root (`"config"` → `"/config"`, etc.) so they only match the intended top-level scratch dirs. Surfaced during a scitex.ai prod outage (hub visitor-slot clones); reported by scitex-hub.

### Added
- **Release CI gate: wheel-from-sdist import smoke.** The publish workflow now builds the sdist, builds a wheel *from that sdist*, installs it into a clean venv, and asserts `import scitex_writer.writer` — so a wheel missing packaged submodules can never publish again. (The pre-existing `import-smoke` used `pip install -e .`, which installs from the source tree and structurally cannot catch a broken sdist.)

## [2.26.0] - 2026-07-07

### Added
- **Clew provenance overlay (`--clew-overlay`).** New compile toggle (manuscript/revision/supplementary) that colors each claim span by its clew verification verdict (verified/suspect/failed/exception) with a 4-state legend, aliasing onto the `SCITEX_WRITER_CLEW_PRESENTATION` master switch; `\vclaim` marks light up from the clew join with zero author edits, degrading loud-but-graceful when no clew feed is present (#262).

## [2.25.1] - 2026-07-07

### Fixed
- **Breakable placeholder-caption edit-path.** The scaffolded placeholder-caption
  edit-path is now wrapped in a breakable `\url{}` to prevent an Overfull `\hbox`
  off-page overflow (#259).

## [2.25.0] - 2026-07-06

### Added
- **PDF annotation → agent feedback loop (design doc).** Design for a loop
  that turns PDF annotations into actionable agent feedback (#247).
- **Opt-in page-footer signature.** A visible "SciTeX Writer" page-footer
  signature, disabled by default (#248).
- **Annotation persist + emit spike.** The writer-owned slice of the
  annotation→feedback loop: persist annotations and emit them (#249).
- **Self-documenting vendored tree.** The vendored tree now carries role
  hint-comments and is set read-only via `update-project` (#250).
- **`\captionfootnote` helper.** A footnote-in-caption marker that expands to
  `\footnotemark` + `\footnotetext` placed after the float (#251).
- **Combined supplement↔main compile target.** `compile.sh all` / `-a` compiles
  supplement and main together in one pass for cross-ref resolution (#252).
- **Pre-compile reference-integrity gate.** Runs by default at `warn`, escalates
  to `error` in research projects (`project-type: research`); `off` disables —
  an opt-out model (#254).
- **Auto-run overflow check after each compile.** A new post-compile "Overflow
  Check" stage runs automatically (#255).
- **Table-decimal consistency warn-lint.** Covers the non-pandas /
  external-`csv2latex` / hand-authored table paths the auto-pad misses (#256).

### Changed
- **Compiled-PDF signature branding.** The compiled-PDF signature now displays
  "SciTeX Writer" rather than the lowercase form (#253).

## [2.24.9] - 2026-07-06

### Added
- **`list-deps` command.** `scitex-writer list-deps --apt` prints the system
  (apt) packages scitex-writer needs, so an environment can be provisioned from
  a single authoritative list (#244).

### Fixed
- **`scitex-writer --version` prints its own version.** The flag was shadowed by
  scitex-dev and reported the wrong package version; it now reports
  scitex-writer's own version (user-facing regression fix, #243).
- **Fail loud on a missing figure at compile time.** A referenced figure that is
  absent now hard-fails the compile instead of silently producing an incomplete
  PDF (#242).
- **Stale-PDF freshness guard.** The compile step now fails loud when the output
  PDF was not actually (re)created, so a stale PDF can never masquerade as a
  fresh build (#241).
- **`render_clew` resolves the git root correctly.** clew rendering now anchors
  to the repository root regardless of the working directory (#240).

## [2.24.8] - 2026-07-06

### Added
- **Pure-Python `count_words` and `citation_style` (Python + MCP).** The two
  remaining shell-port slices now have native Python implementations exposed as
  MCP tools, and the previously-unregistered `checks.py` MCP tools (slice 3, 6
  tools) are wired into the engine — the manuscript-checks surface is now fully
  callable from Python/MCP without shelling out.
- **Interactive inline manuscript hints.** The Details pane gains click-to-jump
  hint rows: latex-log `\ref`/`\cite` hints carry a resolved `location.line`, so
  a hint links straight to the offending manuscript line. Backed by a
  multi-producer, merge-by-source findings feed (`write_feed`), a compile-stage
  API endpoint, and a Details-pane Notifications section (the dynamic-paper data
  layer).
- **Controlled inline figure placement (`\scitexfig{<number>}`).** Figures
  collect in the end "Figures" section by default; to place one in the main
  text at a controlled spot, drop `\scitexfig{01}` where you want it — it
  renders that figure's float there and flags it so it is not also repeated at
  the end. Figures left unplaced still collect at the end (default behaviour
  unchanged). The assembler now writes per-figure standalone floats to
  `contents/figures/compiled/_placeable/<number>.tex` and guards each end-block
  float with `\ifcsname scitexfigplaced@<number>\endcsname`.
- **Controlled inline table placement (`\scitextab{<number>}`).** Same model
  for tables: `\scitextab{01}` renders that table where dropped and skips it in
  the end "Tables" section; unplaced tables still collect at the end. The table
  assembler writes number-keyed placeable copies and guards the end-block input
  with `\ifcsname scitextabplaced@<number>\endcsname`.
- **clew page-1 legend toggle (`legend_first`).** Opt-in one-key toggle to render
  the clew legend on page 1, wired through env var + `.scitex` config; the
  `render_clew_toggles` step emits `\clewpres*` marks from the config.
- **Citation banner + clew-verified render.** A page-1 red citation banner keyed
  to a configurable citation level, plus inline `\clewcite` (citation) and
  `\clewfig` (figure) marks. The compile step now emits `clew_rendered.tex` from
  the clew runtime `claims.json`, stamps the clew tool version onto the
  provenance attestation (read from `attestation.version`), and aligns the clew
  palette to the SciTeX-standard dark/light colors. `render_clew` tolerates the
  clew 0.2.19 / unified 1.5 / 1.6 schemas.
- **Exact undefined-reference reporting.** The post-compile check now lists the
  precise undefined `\ref`/`\cite` keys instead of a generic warning.

### Changed
- **CLI monolith split.** The `_cli` monolith was refactored into per-command
  modules to clear the line-limit, with backward-compat group re-exports
  preserved.
- **`findings` renamed to `hints`.** Operator naming decision, applied across the
  UI surface.
- **`process_tables.sh` split** — the CSV→LaTeX generation functions
  (`csv2tex`, `csv2tex_single_fallback`, `csv2tex_fallback`) were extracted
  verbatim into `process_tables_modules/03_csv2tex.src` (sourced by the
  orchestrator) to keep the file under the size limit; no behaviour change.

### Fixed
- **latexmk empty-aux / stale-aux handling.** `\readwordcount` now tolerates a
  missing file (no emergency stop), and the build forces a clean `latexmk -gg`
  run so bibtex never reads a stale `.aux`.
- **Word count never emits an empty value** — an empty count made `siunitx`
  fatal; it now always emits a number.
- **Stray "Table 0" / "0tables" artifact suppressed** when a manuscript has no
  tables present.
- **Hard compile-timeout ceiling enforced by default** (fail-fast) so a runaway
  compile can't hang indefinitely.
- **CI / audit gate fixes** — resolved the `--new-only` base-ref mismatch, dropped
  a forbidden monkeypatch in clew-version tests, and moved `_system_deps.py` into
  `_core/` to clear the PS-108b flat-file threshold.

## [2.24.7] - 2026-07-01

### Added
- **Citation gate (`check_citations.py`) — fail the build on unresolved scholar
  stubs.** A new pre-compile check (in the `run_provenance_checks.sh` roster)
  scans the manuscript's `\cite` keys and fails when a cited reference is an
  auto-generated scholar stub (`note` contains "Auto-generated stub" or
  `journal` contains "Pending scitex-scholar metadata lookup"). A stub citation
  can never reach a compiled research manuscript. Defaults to **error** for
  research projects (`.scitex/dev/config.yaml project-type: research`), **warn**
  otherwise; overridable via `citations.level` / `SCITEX_WRITER_CITATIONS` /
  `--level`. It reads the bib that bibtex actually reads: the
  `\bibliography{}`/`\addbibresource{}` target resolved relative to the tex and
  **symlink-followed** (real trees point `contents/bibliography.bib` at a
  possibly-legacy enriched bib, not `00_shared`). "No DOI" is deliberately NOT a
  stub trigger (books/arXiv/conference refs legitimately lack one) — surfaced as
  info only, to avoid false positives. This is the compiler-owns half of the
  citation→clew verification contract; the clew-verified half slots in behind
  the same report once scitex-clew defines its batch lookup.

## [2.24.6] - 2026-07-01

### Fixed
- **Compile no longer discards a valid PDF over a non-fatal bibtex/latexmk
  exit.** `latexmk` returns non-zero (exit 12) on a *non-fatal* bibtex warning
  (e.g. a malformed/stub `.bib` entry → "repeated entry" / "I'm skipping
  whatever remains of this entry") even when pdfTeX finalized a complete PDF.
  `cleanup()` treated any non-zero exit as fatal, deleted the just-produced PDF,
  and aborted — losing a valid multi-page PDF over one stub reference. It now
  promotes a PDF that was *freshly produced this run* (present in `logs/`) with
  pages > 0 — read from pdfTeX's per-run `"Output written on … (N pages"` log
  line (immune to a stale PDF), with a `pdfinfo` fallback — and downgrades to a
  WARN pointing at `logs/*.{log,blg}`. The fail-loud-on-no-PDF guarantee
  (2.23.1) is preserved: a stale PDF can never be mistaken for new output.
- **Bibliography merge now de-dupes by cite key.** `deduplicate_entries`
  matched only on DOI and (title, year); a stub entry duplicated across input
  `.bib` files (same cite key, no DOI, differing/absent title) slipped through
  twice → bibtex "repeated entry" → dropped reference. Cite key (entry `ID`) is
  now the first dedup key, since a repeated cite key is exactly what breaks
  bibtex.
- **Flattener injections are idempotent on reflatten.** A repeated
  `--dark-mode` compile re-runs the flattener on content that already carries
  the injected blocks; the dark-mode and build-id (`_build_id`) injections both
  matched the first real `\begin{document}` every run and stacked a second copy
  (duplicated dark-mode override → `\REDENDS`/`\hlref` undefined + stray
  `\begin{document}`). Both are now guarded by a unique sentinel so a second
  flatten is a no-op.

## [2.24.5] - 2026-07-01

### Fixed
- **Flattener no longer injects before a `\begin{document}` that appears inside
  a comment.** The build-metadata (`_build_id.inject_build_metadata`) and
  dark-mode injections targeted `\begin{document}` with a plain `str.replace`,
  which also matched the literal inside a preamble *comment* (e.g.
  `clew_presentation.tex`'s "overridable before `\begin{document}`"). With the
  clew layer active this injected the dark-mode override block mid-preamble —
  before the base `\newcommand`s (`\REDENDS`/`\hlref` undefined) — and
  de-commented the comment tail (`\begin{document}) ---` emitted as code →
  "Missing \begin{document}"), producing ~25 LaTeX errors + page-1 garbage on a
  reflatten. Both injections now anchor to the real line-start `\begin{document}`
  (first match only), so a `\begin{document}` inside any comment is ignored.
- **Clew colophon/signature no longer crashes the compile when the icon asset
  is absent.** `\clewColophonIcon` guarded `\includegraphics{\clewSigIcon}` with
  `\IfFileExists{\clewSigIcon}{…}{}`, but the bare macro could reach the test
  unexpanded (texlive vintage / flattened context), so the false branch never
  fired and a missing `\clewSigIcon` (default `docs/scitex-icon-navy-inverted.png`,
  not vendored) hard-failed with `File \`\clewSigIcon ' not found` whenever the
  signature/colophon was enabled (`\clewpressignaturetrue`). The path is now
  force-expanded to a literal before `\IfFileExists`, so an absent icon degrades
  to a text-only colophon instead of crashing.

## [2.24.4] - 2026-07-01

### Added
- **Fail-loud guard against compiling on a Spartan HPC login node.** Running
  the TeX toolchain (pdflatex/bibtex/latexmk) on a Spartan login node is
  prohibited heavy compute (admins kill it; the account can be sanctioned).
  `compile_{manuscript,supplementary,revision}.sh` now abort early
  (`check_spartan_login.sh`) when on a `spartan-login*` host with no
  `SLURM_JOB_ID`, printing the `srun … bash scripts/shell/compile_manuscript.sh`
  pattern (and the `spartan-tex` helper) instead of a misleading "pdflatex
  missing"/`127`. The check is hostname-based, so it catches absolute-path
  `pdflatex` invocations that slip past command-name guards; it is a no-op
  everywhere else and adds no SLURM coupling to the portable engine (HPC
  incident 2026-07-01, coordinated with scitex-hpc).

## [2.24.3] - 2026-07-01

### Fixed
- **`claims_rendered.tex` is regenerated fresh on every compile (no stale
  `\vclaim` values).** The shell compile path (`compile_{manuscript,
  supplementary,revision}.sh`) never regenerated `00_shared/claims_rendered.tex`
  from `00_shared/claims.json` (the `\vclaim` value SSoT), so a stale or
  hand-edited file — e.g. a legacy "CLEW PROTOTYPE" block — could ship outdated
  values into the PDF. A new "Claims Render" pre-flight stage (`render_claims.sh`
  / `render_claims.py`) now regenerates it before flattening: a no-op when
  `claims.json` is absent, and **fail-loud** (non-zero) when it exists but
  rendering errors. The MCP compile path's `_auto_render_claims` no longer
  swallows render failures silently — it raises, so a broken `claims.json` can
  never silently produce a stale `claims_rendered.tex` (#205).

## [2.24.2] - 2026-06-30

### Fixed
- **Figure assembler no longer destroys user-placed jpgs.** `init_figures`
  previously ran a blanket `rm -rf jpg_for_compilation/*` at the start of every
  figure run, silently deleting real figures materialized directly in
  `jpg_for_compilation/` that have no `caption_and_media/` source to regenerate
  from (they became 9KB "Missing Figure" placeholders → PDF embedded 0 images).
  The clean step now removes only derived **symlinks** (re-created from
  `caption_and_media/` each run) and preserves real files, warning about any
  orphan jpg so it can be moved to `caption_and_media/` as a tracked source.

## [2.24.1] - 2026-06-30

### Fixed
- **Clew presentation layer was broken in 2.24.0.** 2.24.0 shipped only the
  initial cut of the clew layer; the follow-up fixes were stranded on the
  feature branch (the PR merged at the first commit). 2.24.1 lands the real
  layer: the 4-state taxonomy (verified / suspect / unverified / exception),
  verdict-colored `\uwave` markers (the `soul \hl` that swallowed values +
  dumped raw `@decorate` text is gone), line-breakable `\clewval`, the
  self-demonstrating legend, the attestation + explainer, and — critically — a
  **flattener-safe load** (plain top-level `\input` instead of an
  `\IfFileExists` wrapper, which the flattener inlined as a macro-argument body
  and dumped as raw text).
- **`update-project` re-stamps `00_shared/scitex_writer_version.tex`** to the
  vendored version, so the "Compiled by SciTeX Writer" colophon + PDF Creator
  metadata are correct immediately after a re-vendor (no recompile).

### Added
- **Pre-compile version-freshness gate.** `update-project` stamps the
  vendored-from version into `00_shared/.scitex-writer-vendored-version`;
  `check_version_freshness.py` fails loud when the vendored engine is behind
  the installed scitex-writer. `SCITEX_WRITER_VERSION_FRESHNESS`, default
  error. Prevents the silent stale-engine class of bug.

## [2.24.0] - 2026-06-30

### Added
- **Clew provenance layer (opt-in rendering).** `00_shared/latex_styles/clew_presentation.tex`
  renders clew-registered claims inline: `\clewval{id}` substitutes the
  registered value (SSoT) with a verdict-colored wavy underline, `\clewmark{id}{text}`
  marks prose, plus a "Clew Verified" badge, a "Compiled by SciTeX Writer."
  colophon (snake icon), and a self-demonstrating legend. 4-state palette
  (verified / suspect / unverified / exception); writer owns the *rendering*,
  scitex-clew emits the *data* (`00_shared/clew_rendered.tex`). All four
  features are independent opt-in toggles, default off (#192).
- **Pre-compile clew provenance gate.** `check_clew_verify.py` re-verifies every
  clew-registered claim against its bound source before compiling; default
  `error` for research projects, with a `require_claims` tightening knob
  (`SCITEX_WRITER_CLEW_VERIFY`) (#191).
- **Post-compile verification gate (fail loud on a deficient PDF).** A new
  "Compile Verification" stage fails the compile non-zero when the compiled
  `.tex` references `\includegraphics` (N>0) but the PDF embeds 0 images — a
  silent figure-miss that a clean log would not catch — plus secondary log
  deficiency signals (`SCITEX_WRITER_COMPILE_ARTIFACTS`, default error) (#194).

### Fixed
- **Fresh-checkout compiles no longer silently break.** The flattener now
  resolves preamble style `\input`s against `00_shared/latex_styles` when
  absent from `contents/` (the dev symlink is not committed), and FAILS LOUD if
  a preamble style is still missing — instead of emitting `% SKIPPED` and
  producing a broken PDF on exit 0 (#193).

## [2.23.1] - 2026-06-29

### Fixed
- **Compile now FAILS LOUD when no PDF is produced.** `compile_{manuscript,
  supplementary,revision}.sh` invoked the PDF-generation stage without checking
  its exit code, so a pdfTeX Fatal error that produced no PDF still exited 0
  (only printing an `ERRO:` line). Each now propagates the non-zero result and
  aborts, so a missing/failed PDF can never be mistaken for success (#188).
- **`microtype` no longer breaks elsarticle.** Font expansion is fatal on
  non-scalable fonts ("auto expansion is only possible with scalable fonts" →
  no output PDF); loaded now as `[protrusion=true,expansion=false]` (#188,
  regression from #187).
- **png→jpg figure conversion: Pillow fallback + fail-loud.** When ImageMagick
  is absent the converter now falls back to Pillow, and fails loud if neither
  backend exists, instead of emitting a `.txt` placeholder that broke
  `\includegraphics` (#184).
- **Per-column table decimal alignment.** csv→LaTeX aligns each numeric column
  to a consistent precision (`0.35` → `0.350` alongside `0.333`; integer-valued
  cells pad in a fractional column; all-integer columns stay bare). Default
  caption no longer title-cases the name (acronyms survive) (#185).
- **Supplementary `S`-prefixed numbering by default** (Figure S1, Table S1) via
  the `02_supplementary` template (#186).

### Added / Changed
- **Preamble defaults**: `microtype` (protrusion) + `\emergencystretch` and
  full-width **justified captions** (light + dark mode) in the shared styles;
  CSV table-header convention documented (#187).

## [2.23.0] - 2026-06-29

### Added
- **Unified pre-check severity framework — all 8 checks on one shared resolver.**
  New stdlib-only `scripts/python/_severity.py::resolve_level(...)` is the single
  source of truth for a check's effective level, resolved by the documented
  precedence (CLI `--level` > per-check `SCITEX_WRITER_<CHECK>` env > project
  `./config.yaml` `<check>.level` > user config > per-check default), with two
  tightening-only overlays: the legacy `strict` alias and `SCITEX_WRITER_LINT_STRICT`
  (scoped to `limits`+`overflow`). `repair` is honored only for `paper_symlink`.
  Adopted across `limits`, `overflow`, `paper_symlink`, `media_provenance`,
  `caption_footnote`, `ref_integrity`, `references`, `float_order`. Per-check
  defaults preserved (back-compat exact); see
  `docs/03_DESIGN_SEVERITY_MODEL_CONTRACT.md` (§9 ratified). `references` and
  `float_order` gain an `--level`/env severity knob (default stays `error`); a
  config `level: off` (which YAML coerces to bool) is honored, with a loud hint
  on a genuinely invalid value (never crashes the build).
- **Reference-integrity pre-compile gate** (`scitex-writer check-ref-integrity`,
  `checks.ref_integrity()`): validates figure/table `\ref`, `\cite`-in-bib, and
  `supple-` xrefs (with explicit "supplement not compiled" messaging), reports all
  at once. Default `error`; env `SCITEX_WRITER_REF_INTEGRITY`.
- **`\footnote`-in-`\caption{}` lint** (`check-caption-footnote`,
  `checks.caption_footnote()`) — errors by default on a fatal footnote inside a
  caption argument. Env `SCITEX_WRITER_CAPTION_FOOTNOTE`.
- **Shared-metadata single source of truth.** Title, authors, journal name, and
  keywords are now sourced from `00_shared/` by the manuscript, supplementary,
  AND revision builds (diffs inherit via `latexdiff`), so they can never drift.
  `00_shared/title.tex` exposes `\scitexmanuscripttitle`; the supplementary title
  derives from it (`Supplementary Material for: <title>`). `00_shared/{title,
  authors,...}.tex` are consumer-owned (preserved on re-vendor).

### Fixed
- **`lineno`↔`siunitx` frontmatter error.** Load `lineno` before `siunitx` so a
  `siunitx` "Invalid number" no longer aborts at `\end{frontmatter}`.
- **bibtex not re-run on a `.bib`-only edit (stale `.bbl` → wrong PDF).** The
  bibliography-merge step clears a stale `.bbl`/`.fdb_latexmk` when any source
  `.bib` is newer, forcing bibtex to regenerate.
- **Supplement cross-references rendered as `?`.** The supplement `.aux` is now
  exposed at doc-root (after the cleanup stage) so `xr-hyper` resolves `supple-`
  refs from the main document.
- **Dark-mode table zebra stripe was illegible.** The csv→LaTeX converter emits
  `\rowcolor{lightgray}` (the theme color, dark-aware: gray 0.95 light / 0.2 dark)
  instead of a literal `gray!10`, so striped-row text stays readable in both modes.

## [2.22.0] - 2026-06-26

### Added
- **System-deps provider (SSoT for LaTeX apt packages).**
  `scitex_writer._system_deps:provide()` is registered as a
  `scitex_dev.system_deps` entry-point, so the ecosystem aggregator and
  container image builds install scitex-writer's LaTeX toolchain from a single
  source of truth instead of a hand-maintained list. Declares the texlive set
  (base/recommended/extra, fonts-recommended/-extra, science, pictures,
  publishers, luatex, xetex, bibtex-extra, lang-english, plain-generic) plus
  `latexmk`, `latexdiff`, `chktex`, `texlive-extra-utils`, `parallel`, and
  `biber`. Standalone emit: `python -m scitex_writer._system_deps`.
- **`biber` available alongside bibtex.** bibtex/natbib remains the default
  bibliography path; `biber` is now in the dependency set so biblatex-based
  manuscripts compile out of the box (opt-in per project; not the default).
- **`media-provenance` check** (`scitex-writer check-media-provenance`, also
  `checks.media_provenance()`) — flags figure/table media in
  `caption_and_media/` that are raw files rather than symlinks generated from
  `scripts/`. Severity (`off`/`warn`/`error`) and the `require_under_scripts`
  strict mode are config-driven; default is `off`.

### Changed
- **Provenance/symlink checks are now enforced at compile time.** Both the
  shell compile gate (`compile_{manuscript,supplementary,revision}.sh`) and the
  Python `validate_before_compile()` API path run `paper-symlink` and
  `media-provenance` at their configured severity before any pdflatex work:
  `off`/`warn` never block, `error` aborts the compile (fail-loud). Previously
  setting a check to `error` was a silent no-op at compile time.
- **`paper-symlink` default severity is now `warn`** (was `off`), so a drifted
  `paper` link surfaces by default without blocking.

### Fixed
- **latexmk engine swallowed its real exit code.** `compile_with_latexmk` read
  `$?` after a `latexmk ... | grep` pipe, capturing grep's exit (always 0 when
  there is output) instead of latexmk's. A failed build reported success and
  `cleanup()` kept the stale PDF. It now propagates latexmk's real exit code, so
  broken builds fail loud and the stale PDF is removed.
- **Container/compile honesty + fail-loud.** A missing or broken `yq`, or an
  unavailable pre-built container, now fails loudly with hints instead of
  cascading from empty paths or silently using a stale artifact.
- **csv→LaTeX rendering** preserves acronyms and inline math: dropped forced
  title-casing and passes values containing `$`/`\` through verbatim.

### Docs
- Recorded writer skill learnings (dark-mode caveat, fail-loud compile,
  check-severity env vars) and a shared severity-model contract proposal.

## [2.21.0] - 2026-06-25

### Added
- **`paper` symlink check** (`scitex-writer check-paper-symlink`, also
  `checks.paper_symlink()`) — detects when the top-level `paper` convenience
  link to `.scitex/writer` has drifted into a real directory (two diverging
  manuscript copies). Severity is a user-level knob (`off`/`warn`/`error`/
  `repair`) read from `SCITEX_WRITER_PAPER_SYMLINK` or
  `~/.scitex/writer/config.yaml`. Repair never destroys diverged content — a
  divergent `paper/` directory is preserved (backed up) and only converted with
  an explicit `--force-after-backup`.

### Fixed
- **`update-project` no longer copies the package's own source into your
  project** — it previously vendored the entire `scitex_writer` Python package
  (thousands of files) into every consumer project, which made the updater
  unusable for re-syncing. It now syncs only the engine/template files
  (scripts, build scripts, `base.tex`, styles, `Makefile`).
- **Compile dependency check no longer hangs when a container image cannot be
  downloaded** — in a restricted or offline shell the check used to stall
  forever trying to pull a TeX/Mermaid/ImageMagick container. Pulls are now
  time-boxed (`SCITEX_WRITER_CONTAINER_PULL_TIMEOUT`, default 300s) and fail
  loud with hints (install natively, pre-build the container, or raise the
  timeout) instead of hanging.

## [2.20.0] - 2026-06-23

### Added
- **Drift detection in `update-project`** — the update command now compares a
  project's active, compiled style files
  (`01_manuscript/contents/latex_styles/*.tex`, and the supplementary and
  revision equivalents) against the template and reports any that have drifted,
  so a project whose engine files fell behind can be brought back in line. Safe
  by default: it previews changes unless you pass `--yes`, backs up every file
  it replaces, and refuses to run on a project with uncommitted changes unless
  you pass `--force`.

### Fixed
- **Release automation no longer depends on the `gh` command-line tool** — the
  step that creates the GitHub release page now uses a built-in release action,
  so it succeeds on build servers that do not ship that tool. Previously the
  package published to PyPI but the GitHub release page was silently skipped.

## [2.19.0] - 2026-06-22

### Added
- **Config-driven section/reference limits** with a fast pre-compile gate. New
  `limits:` block in `config/config_manuscript.yaml` (per-IMRD word caps +
  reference cap) enforced by `scripts/python/check_limits.py` inside
  `validate_before_compile` (runs before any pdflatex pass). Warn-by-default;
  `--strict` / `limits.strict` / `SCITEX_WRITER_LINT_STRICT=1` promote breaches
  to errors (non-zero exit). Exposed via `checks.limits()` and the
  `scitex-writer check-limits` CLI.
- **`theme: light|dark` config knob** resolved in `compile_tex_structure.py`
  (precedence: CLI flag > env > config > light; invalid value fails loud).
- **Duplicate-heading detector** (`scitex-writer check-references`): flags a
  `\section` title rendered twice in the compiled manuscript (e.g. "Figures").

### Fixed
- **Wide tables no longer overflow / vanish**: figures cap `\includegraphics`
  height at `figures.max_height_frac` (default `0.78\textheight`,
  `keepaspectratio`) so captions keep their space, and wide tables shrink-to-fit
  via a shrink-only `\resizebox` in the Python/MCP table paths.
- **Duplicate "Figures" heading** when a manuscript has no figures: the
  generated fallback header no longer emits its own `\section*{Figures}`
  (base.tex is the single source).
- **Word-count thousands separator**: counts render as `1,259` (was `1259`).

## [2.18.0] - 2026-06-21

### Changed
- **Reconcile `develop` and `main` into a single 2.18.0 release.** `develop`'s
  single-seam `_compile` design (`run_compile(..., command_runner=...)`) and its
  no-mocks `_compile` test suite are the canonical implementation; `main`'s
  parallel 4-seam rewrite (`runner_fn`/`validator_fn`/`output_finder_fn`/
  `script_resolver_fn`) is dropped. The develop test suite covers every
  behavioral scenario the main suite exercised (renamed/consolidated), minus the
  signature-introspection tests that were specific to the dropped 4-seam design.

### Added (salvaged from `main`)
- **Mermaid crash-early precheck** (`_utils/_mermaid_precheck.py`,
  `check_mmdc_or_raise`): fail loudly with an actionable message when `mmdc`'s
  headless-Chromium dependency is broken (missing `libnspr4` under apptainer)
  instead of SIGSEGV-ing mid-compile (#132).

### Fixed (salvaged from `main`)
- **Packaging:** `[tool.hatch.build.targets.sdist]` now ships only the Python
  package + project metadata and excludes the top-level manuscript scratch
  directories, whose absolute-path symlinks made `hatchling` sdist builds fail
  with `tarfile.AbsoluteLinkError` (#1f4e039).
- **CLA workflow:** `cla.yml` reads `GH_PERSONAL_ACCESS_TOKEN` (PS-168).
- Author metadata email corrected to `ywatanabe@scitex.ai`.

## [2.17.3] - 2026-06-03

### Changed
- **Adopt the per-package `~/.scitex/writer/containers/<tool>.sif` convention
  for SIF paths (#117).** Configs, shell modules, installation scripts, and
  Makefile now point at the canonical per-package containers root (operator
  design 8566 + sac PR #293). `command_switching.src` extracts a shared
  `_writer_resolve_sif(tool, var)` helper that resolves canonical first,
  falls back to the legacy `./.cache/containers/<tool>_container.sif` with a
  `[DEPRECATED]` log line on hit (keeps pre-migration caches working until
  rebuilt via `scitex-writer containers install <tool>`). The canonical
  `~/.scitex/writer/containers/texlive.sif` artifact built earlier today is
  picked up immediately on upgrade — no rebuild required for texlive.
  Mermaid / tectonic / imagemagick still need their builds in a separate
  follow-up (P1.b of the brand-wide ecosystem containers/bin migration).
- 4-way duplication across `setup_latex_container`,
  `setup_tectonic_container`, `setup_mermaid_container`,
  `setup_imagemagick_container` collapsed via the shared resolver helper:
  `command_switching.src` 528 → 507 lines.

## [2.17.2] - 2026-05-26

### Fixed
- **sdist build failure** — absolute symlinks (`00_shared/scholar/library`)
  in the repo root now excluded from the source distribution via
  `[tool.hatch.build.targets.sdist] exclude`. v2.17.1 release aborted at
  the build step; this is the corrected release.

## [2.17.1] - 2026-05-26

### Changed
- **Test suite fully de-mocked.** Every `unittest.mock`/`pytest-mock`/`monkeypatch`
  call replaced with real seams (injectable `clone_fn`, `command_runner`, `handler`
  callables) and hand-rolled fakes (skeleton project directory, fake `Popen` process,
  real filesystem operations on `tmp_path`). 1092→47 PA-307 TQ violations (-95.7%).
  Covers: `compile_content`, `Writer`, `manuscript`/`supplementary`/`revision`,
  `runner`, `checks`, `watch`, `migration`, `scholar_cli`, `thumbnails`,
  `clone_writer_project`, `ensure_project_exists`, `argv`-dependent CLI tests,
  smoke imports.

### Fixed
- **Audit gate PATH resolution** — `test_audit_all_clean` now prepends
  `sys.exec_prefix/bin` to `PATH` so the project venv's `scitex-dev` is resolved
  before any system-installed copy that cannot locate the repo root.

## [2.17.0] - 2026-05-08

### Changed (BREAKING — MCP tool names)
- **MCP tool naming aligned with Python API `<noun>_<verb>` convention.** Resolves the scitex-dev `audit-mcp-tools §6` parity rule. Clients that call MCP tools by name must update; signatures and behaviour are unchanged.
  - `bib`: `add_bibentry`/`get_bibentry`/`list_bibentries`/`list_bibfiles`/`remove_bibentry`/`merge_bibfiles` → `bib_add`/`bib_get`/`bib_list_entries`/`bib_list_files`/`bib_remove`/`bib_merge`
  - `claim`: `add_claim`/`get_claim`/`list_claims`/`remove_claim`/`format_claim`/`render_claims` → `claim_<verb>`
  - `figures`/`tables`: `add_figure`/`list_figures`/`archive_figure`/`convert_figure`/`pdf_to_images` (and table equivalents incl. `csv_to_latex`/`latex_to_csv`) → `figures_<verb>` / `tables_<verb>`
  - `project`: `clone_project`/`get_project_info`/`get_pdf`/`list_document_types` → `project_<verb>`
  - `checks`: `check_float_order`/`check_references` → `checks_<verb>`
  - `guidelines`: `guideline_get`/`guideline_build`/`guideline_list` → `guidelines_<verb>(_sections)`
  - `migration`: `import_overleaf`/`export_overleaf` → `migration_from_overleaf` / `migration_to_overleaf`
  - `prompts`: `prompts_asta` → `prompts_generate_asta`
- All names are still `writer_`-prefixed at the MCP boundary (e.g., `writer_bib_add`).

### Fixed
- `audit-zero` campaign — cleared all `scitex-dev ecosystem audit-all scitex-writer` violations: `PS108b`/`SK109`/`SK302` and the §6 MCP parity gap. Test tree migrated from `tests/python/` to `tests/scitex_writer/` mirroring `src/scitex_writer/`; CI workflow paths updated; `tests/develop/test_audit.py` skip_rules cover the upstream-only `§1` umbrella-bridge rule.
- `figures.archive` and `tables.archive` are now in `__all__` so the public API parity check sees them.

## [2.16.1] - 2026-04-21

### Fixed
- **CI: missing deps.** v2.16.0 green-lit by local tests but failed CI because three dependencies were implicit (worked via `pip install -e` sibling discovery on dev machines, not on CI):
  - `Pillow` — core (thumbnail service); added to `dependencies`.
  - `scitex-ui>=0.1.0` — core (editor + viewer templates extend `scitex_ui/standalone_shell.html`); added to `dependencies`.
  - `scitex-logging` — removed as an implicit dep by switching `_ports/workspace.py` + `_ports/thumbnails.py` to stdlib `logging`.
- **Lint F401.** `handle_citation` is imported for parametric URL dispatch in `views.py` but ruff (correctly) flagged it as unused; added to `__all__`.

No API change — same behaviour as 2.16.0 on machines where the implicit deps happened to be on PATH.

## [2.16.0] - 2026-04-21

Closes scitex-cloud **#133** — Living Paper (interactive claim verification). Writer-side implementation; since 2.15.0 made local and cloud share one editor, the feature lands entirely in writer.

### Added
- **Claims tab in editor's PDF pane** — populates the previously-empty `#claims-view` with the same claim cards the viewer shows. Click a card → inline detail pane + DAG rendering; click "Find in source" → Monaco reveals the `\vclaim{<id>}` line. Lazy-loaded on first tab open; refreshes after each compile.
- **`claims-list.ts`** — shared module for claim cards, verification badges, and DAG rendering. Used by both editor and viewer so they stay consistent.
- **`onAfterCompile(cb)`** hook on `CompileController` — lets downstream UI (currently Claims tab) refresh after a successful or failed compile.

### Changed
- **`\vclaim` macro emits `\hypertarget{vclaim-<id>}{…}`** on first expansion (via a one-shot flag). PDF.js can now locate claim text for future hover-popup work. Subsequent `\vclaim{id}` calls skip the anchor to avoid hyperref's duplicate-destination warning.
- Mermaid CDN script now loaded in `editor.html` alongside `viewer.html`, so DAG rendering works in both contexts.

### Out of scope (per #133)
- PDF text-layer hover popups (needs SyncTeX positional mapping — deferred per the issue body).
- Static `claims_metadata.json` sidecar for external PDF readers — the live `api/claims-metadata` endpoint serves the editor/viewer UX; sidecar is a follow-up portability item.
- Real-time verification re-runs from the popup.

## [2.15.0] - 2026-04-21

Closes issue **#82** — Flask `_editor` app fully ported to Django `_django`, rich cloud-feature parity, optional scholar bridge, and a generic thumbnail service. 28 commits since 2.14.1.

### Added
- **Django editor** (`scitex_writer._django`) — port of the retired Flask `_editor` app with the same API surface and Flask removed entirely. Uses `scitex-ui`'s `standalone_shell.html` for the three-column workspace shell and `scitex-app`'s `run_standalone()` for the dev server. (#84, #85)
- **Monaco LaTeX editor** via Vite bundling, with LaTeX syntax highlighting, section tabs, and automatic layout on shell-pane show/hide. (#86)
- **PDF preview + compile UI** in the editor, including log drawer, lamp status, and Preview / Full compile modes. (#87)
- **Insert icon-bar** (Cite / Fig / Table / Collab / History) + figures & tables API handlers. (#88)
- **Viewer module** (`/viewer/` route) — claims overlay, DAG render, and citation hover. Unblocks Living Paper integration. (#89)
- **Rich citation panel** ported from scitex-cloud — multi-select via Ctrl/Cmd-click, drag into Monaco to insert `\cite{k1,k2}`, Monaco `\cite{}` completion + hover provider that renders scholar metadata. (#90)
- **Scholar bridge** (`scitex_writer._ports.scholar`) — **optional** one-way consumer of `scitex-scholar>=1.2.1`. `SCHOLAR_AVAILABLE` flag; resolves DOIs via `index.db` SELECT when present (fast path), MASTER-scan fallback. `SCHOLAR` extras: `pip install scitex-writer[scholar]`. Writer works without scholar installed — UI degrades to bare bib cards. (#90)
- **Scholar Django endpoints**: `api/scholar/{status,library,enrich,add-to-manuscript}` + `api/bib/entries` now returns nested `scholar` metadata when a DOI matches a MASTER entry. (#90)
- **Workspace port** (`scitex_writer._ports.workspace`) — idempotent `<project>/00_shared/scholar/library → ~/.scitex/scholar/library/` symlink. Called from `get_or_create_project`. (#90)
- **Scholar shell-out** (`scitex_writer._ports.scholar_cli`) — Enrich button always visible; shells out to `scitex-scholar` CLI (or `python -m scitex_scholar`), shows install hint when neither is on PATH. (#90)
- **Generic thumbnail service** (`scitex_writer._ports.thumbnails`) — Pillow-based image thumbs (PNG/JPG/JPEG/JFIF/GIF/WEBP/BMP/TIFF/TIF/ICO/HEIC/AVIF), `pdftoppm` for PDF, `rsvg-convert` for SVG, pandas+matplotlib preview (styled blue header + zebra rows) for CSV/TSV/XLSX/XLS/ODS. Cache-keyed by `sha1(abs_path + mtime)` under `00_shared/thumbnails/{figures,tables}/`. No figrecipe coupling — aggregates any media files discovered under `caption_and_media/`. (#90)
- **`api/thumbnail` handler** + `media_path` / `media_ext` / `thumbnail_url` on figure/table API responses. Insert panel now renders a thumbnail grid when entries have them. (#90)
- **PDF theme toggle** in the PDF pane (auto / light / dark) — cycles through three states persisted in localStorage; independent of the editor UI theme so authors can preview a light PDF while editing in dark mode. (#90)
- **Dark-mode compile wiring** — editor theme drives `compile(..., dark_mode=True/False)`, which injects `00_shared/latex_styles/dark_mode.tex`. Figures explicitly preserved. (#90)
- **Details right panel** — sections for Compilation (Preview / Full), Overleaf, Prism (OpenAI), Project, and Shortcuts. Compilation section shows live status dots from the compile controller. (#90)
- **Favicon set** — 16 / 32 / 64 / 180 / 192 / 512 px PNGs + an SVG wrapper embedding the 512 px source. Tagged with `sizes=` so browsers self-select. (#90)
- **Keyboard-shortcut icon** in toolbar that expands the Shortcuts section in Details. (#90)
- **Download-PDF button** in the PDF toolbar. (#90)
- **Section dropdown** next to the doc-type dropdown; **Collab tab** with self-host hint pointing at scitex-cloud (AGPL-3.0). (#90)
- **`pyproject.toml` optional-dependency** `[scholar]` pinning `scitex-scholar>=1.2.1`. (#90)
- **`_ports/` test suite** — 27 unit tests covering scholar bridge (DB-preferred + MASTER fallback, dangling symlink, case-insensitive DOI lookup), thumbnails (image + CSV + placeholder + cache-key invalidation), scholar_cli shell-out, and workspace symlink semantics. (#90)
- **Ported 9 cleanup/lint commits** from upstream shell-script work (#79 followups). Drops 100% of shellcheck warnings in `scripts/shell/**`.

### Changed
- **Flask removed.** `scitex_writer._editor` is gone; all editor behaviour now lives in `scitex_writer._django`. (#84)
- Editor template now loads Vite-built `assets/index.css` so Monaco styles apply correctly. Previously relied on an inlined CSS block that diverged from the bundled output. (#90)
- `.u-hidden` class now beats panel-specific `display: flex` via `!important` — insert/details panels stay hidden when toggled off regardless of panel-local rules. (#90)
- Standalone shell hides empty shell panes (Console, Files, Viewer) so the writer editor gets the full viewport. Re-shows them in cloud mode where those panes are populated. (#90)
- Compile API request now includes `dark_mode: bool`; `ProjectState.dark_mode` persisted per-project as the fallback.
- Citation cache invalidated after Enrich / Add-to-manuscript — Monaco `\cite{}` autocomplete no longer shows stale entries for up to 60 s after a library update.
- Drag-and-drop uses a custom `application/x-scitex-cite` MIME in addition to text/plain, so arbitrary text drops don't trigger the cite-insert path.
- `claims_rendered.tex` emits portable `\providecommand` + `##` tokens so users can `\input{}` without colliding with existing definitions.
- Renamed `\stxclaim` → `\vclaim` (debrand to "verifiable-claim").
- CLA workflow `issue_comment` trigger now gated on URL shape rather than `issue.pull_request` — fixes spurious CI failures.

### Fixed
- `.u-hidden` specificity on shell-composed panels (#90).
- `lint(F841)`: drop unused `Client` import in `_django` test suite (#84).
- `ensure_workspace()` now creates `.scitex/writer/` as a hidden dotfile dir.
- `merge_bibliographies` output-path handling (absolute paths + subdirs + self-exclusion).
- Word-count formatting: comma separators + per-section breakdown; uses portable `sed` rather than locale-dependent `printf`.
- `find` calls in shell scripts bounded with `-maxdepth 1`; deep walks use explicit `command find` override.
- SPDX license identifier normalized to `AGPL-3.0-only`.



## [2.9.0] - 2026-03-14

### Added
- feat: Wire `docs` subcommand into scitex-writer via scitex_dev mixin

### Fixed
- fix: Use public FastMCP 3.x API instead of removed `_tool_manager`
- fix: Update Result schema docs from `next_steps` to `hints_on_error`

### Changed
- chore: Gitignore pre-built `_docs/` directory

## [2.8.1] - 2026-03-12

### Added
- feat: CLA, CONTRIBUTING.md, and CLA Assistant workflow

### Fixed
- fix: Check directory has content before skipping clone in `ensure_workspace()`

### Changed
- refactor: Remove 39 `[writer]` docstring tag prefixes from MCP tools
- chore: Gitignore manuscript PDFs

## [2.8.0] - 2026-03-10

### Added
- feat: Overleaf migration tools (import/export)

### Fixed
- fix: Remove `from __future__ import annotations` from MCP tool files

## [2.7.2] - 2026-03-08

### Added
- feat: Claim feature — traceable scientific assertions
- feat: Update command and version stamps

### Fixed
- fix: Audit fixes — hide internal dataclasses, add claim tests, update docs
- fix: Resolve CI failures — noqa for internal imports, update FastMCP tool API

## [2.7.1] - 2026-03-06

### Fixed
- fix: Remove stale `export.py` and exclude MCP handlers from coverage
- fix: Resolve CI failures — remove unused imports, exclude editor from coverage

## [2.7.0] - 2026-03-04

### Added
- feat: Standalone GUI editor (`scitex-writer gui`, `sw.gui()`)
  - Browser-based LaTeX editor with CodeMirror 5 (syntax highlighting, search, fold)
  - pdf.js PDF preview with page navigation and zoom controls
  - File tree sidebar with project structure
  - One-click compilation (manuscript/supplementary/revision)
  - Bibliography browser with click-to-insert citations
  - Dark/light mode toggle (matches scitex-cloud colors)
  - Resizable panels, file tabs with unsaved indicator
  - Docker support (`Dockerfile.gui`, `docker-compose.gui.yml`)
  - Flask as optional dependency: `pip install scitex-writer[editor]`

### Changed
- refactor: Minimize Python API surface

## [2.6.7] - 2026-03-02

### Added
- feat: DRY dark mode colors via config, add `dark_mode` to all MCP tools

### Fixed
- fix: Audit findings — engine bug, broken examples, coverage threshold

## [2.6.6] - 2026-02-28

### Changed
- refactor: Rename `compile_content_document` → `tex_snippet2full`

### Fixed
- fix: Add `.gitkeep` to `03_revision/contents/tables/` for CI compilation
- ci: Add all three doc types to compilation CI tests

## [2.6.5] - 2026-02-26

### Added
- feat: `ensure_workspace()` for lazy writer workspace creation
- feat: Descriptive titles for PDF bookmarks

### Fixed
- fix: Use project scripts directory for content compilation
- ci: Update actions/setup-python to v5, add Python 3.13 to test matrix
- fix: Resolve CI lint errors and PIL import failure in tests

## [2.6.4] - 2026-02-22

### Added
- feat: Validation checks for pre-compilation
- ci: PyPI publish workflow on GitHub release

### Fixed
- fix: Compilation bugs and template improvements
- fix: Watch mode respects `SCITEX_WRITER_DARK_MODE` env var

## [2.6.2] - 2026-02-18

### Fixed
- fix: Dark mode compilation and env var passthrough (Issue #43)
- fix: Clean compiled figures directory before regeneration (Issue #41)

### Changed
- chore: Parse `pyproject.toml` as single source of truth for version

## [2.6.1] - 2026-02-16

### Fixed
- fix: Update dark mode tests to match Monaco color scheme

## [2.6.0] - 2026-02-14

### Added
- feat: arXiv export feature (`make manuscript-export`)
- feat: `make check` for pre-compilation validation
- feat: Backward-compatible Makefile aliases for README targets

### Fixed
- fix: Audit fixes — add export to `__all__`, help to watch script, update README
- fix: Add timeout to diff compilation to prevent infinite loops

### Changed
- refactor: Prefix pattern for Makefile targets, update DPI to 600

## [2.5.4] - 2026-02-09

### Changed
- refactor: Split monolithic `_mcp/handlers.py` (571 lines) into `handlers/` package
  - `_project.py`: clone, info, PDF paths, document types
  - `_compile.py`: manuscript, supplementary, revision compilation
  - `_tables.py`: CSV/LaTeX table conversions
  - `_figures.py`: pdf_to_images, list_figures, convert_figure
- feat: Default DPI for `pdf_to_images` increased from 150 to 600

## [2.5.3] - 2026-02-08

### Changed
- refactor: Content compilation moved to proper shell/Python API/MCP architecture
  - Business logic in `_compile/content.py`, MCP layer is thin wrapper
  - Shell script `scripts/shell/compile_content.sh` for latexmk invocation
  - Python document builder `scripts/python/tex_snippet2full.py`

### Fixed
- fix: Dark mode PDF uses Monaco colors (#1E1E1E bg, #D4D4D4 text)
- fix: Preview compilation failures due to missing compile API
- fix: Lazy-import MCP server to avoid pydantic/fastmcp conflicts at import time

## [2.2.1] - 2026-01-20

### Added
- Full MCP tool suite migrated from scitex.writer (13 tools total)
  - clone_project, compile_manuscript, compile_supplementary, compile_revision
  - get_project_info, get_pdf, list_document_types
  - csv_to_latex, latex_to_csv, pdf_to_images
  - list_figures, convert_figure, scitex_writer

### Changed
- Python MCP package version: 0.1.2
- Refactored MCP module structure (_server.py, _mcp/handlers.py, _mcp/utils.py)

## [2.2.0] - 2026-01-19

### Added
- Demo examples in `examples/` directory
  - Org-mode session export
  - PDF exports (demo session, manuscript, revision)
  - Video demo with thumbnail
- Improved MCP server instructions for AI agents
  - Absolute path guidance for Claude Code
  - BASH_ENV workaround documentation
  - Figure/table caption format examples

### Fixed
- bibtexparser correctly classified as required dependency (was optional)
- Shellcheck compliance in check_dependancy_commands.sh
  - Proper variable quoting (SC2046/SC2086)
  - Removed unused GIT_ROOT variable (SC2034)
  - Separated local declarations from assignments (SC2155)
- Script portability improvements with $PROJECT_ROOT paths
- Bibliography symlink (00_shared/bibliography.bib) now tracked in git

### Changed
- Python MCP package version: 0.1.1

## [2.1.0] - 2026-01-18

### Added
- Python MCP package published to PyPI (`pip install scitex-writer`)
- CLI commands: `scitex-writer --version`, `scitex-writer mcp start`
- AGPL-3.0 license
- CI workflows for testing and publishing

## [2.0.0-rc4] - 2026-01-09

### Added
- `scripts/maintenance/strip_example_content.sh` - Minimal template creation tool (#14)
- Automatic preprocessing artifact initialization on compile (#12)

### Fixed
- Working directory handling in compile scripts (#13)
  - Scripts now resolve project root from script location
  - Works correctly when invoked from any directory (MCP, CI/CD, IDEs)
  - Auto-initialization of preprocessing artifacts if missing
- Minimal template option for faster project setup (#14)

### Changed
- Project structure reorganization:
  - Moved `Dockerfile` to `scripts/containers/`
  - Moved `requirements/` to `scripts/installation/requirements/`
  - Created `scripts/maintenance/` for maintenance tools
- Updated documentation paths in README and container setup instructions
- Compile scripts now use absolute path resolution for better portability
- Shellcheck compliance improvements

## [2.0.0-rc3] - 2025-11-18

### Added
- AI prompts for scientific writing assistance
  - Abstract writing guidelines
  - Introduction writing guidelines
  - Methods writing guidelines
  - Discussion writing guidelines
  - General proofreading guidelines

## [2.0.0-rc2] - 2025-11-12

### Added
- Three-engine compilation system (Apptainer, Docker, Native)
- Auto-detection of available compilation engines
- Parallel asset processing for faster compilation

### Changed
- Improved compilation logging with stage timestamps
- Streamlined configuration loading

## [2.0.0-rc1] - 2025-11-08

### Added
- Complete LaTeX manuscript compilation system
- Automatic figure/table processing
- Bibliography merging from multiple sources
- Version tracking with diff generation
- Support for manuscript, supplementary, and revision documents

### Changed
- Restructured project for better modularity
- Separated configuration from scripts

[Unreleased]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.17.2...HEAD
[2.17.2]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.17.1...v2.17.2
[2.17.1]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.17.0...v2.17.1
[2.17.0]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.9.0...v2.17.0
[2.9.0]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.8.1...v2.9.0
[2.8.1]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.8.0...v2.8.1
[2.8.0]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.7.2...v2.8.0
[2.7.2]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.7.1...v2.7.2
[2.7.1]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.7.0...v2.7.1
[2.7.0]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.6.7...v2.7.0
[2.6.7]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.6.6...v2.6.7
[2.6.6]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.6.5...v2.6.6
[2.6.5]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.6.4...v2.6.5
[2.6.4]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.6.2...v2.6.4
[2.6.2]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.6.1...v2.6.2
[2.6.1]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.6.0...v2.6.1
[2.6.0]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.5.4...v2.6.0
[2.5.4]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.5.3...v2.5.4
[2.5.3]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.2.1...v2.5.3
[2.2.1]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.2.0...v2.2.1
[2.2.0]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.0.0-rc4...v2.1.0
[2.0.0-rc4]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.0.0-rc3...v2.0.0-rc4
[2.0.0-rc3]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.0.0-rc2...v2.0.0-rc3
[2.0.0-rc2]: https://github.com/ywatanabe1989/scitex-writer/compare/v2.0.0-rc1...v2.0.0-rc2
[2.0.0-rc1]: https://github.com/ywatanabe1989/scitex-writer/releases/tag/v2.0.0-rc1
