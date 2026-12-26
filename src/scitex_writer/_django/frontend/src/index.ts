/**
 * SciTeX Writer entry point — Monaco LaTeX editor with section navigation.
 * Bundled by Vite; output lands at `static/writer/assets/index.js` and is
 * loaded by `editor.html` as a module script.
 */

import {
  MonacoEditor,
  registerLatexLanguage,
  waitForMonaco,
} from "@scitex/sdk/ui/monaco-editor";

import { PERSON, PROJECT_DIR, PROJECT_ID, projectInfo } from "./api";
import type { SectionEntry } from "./api";
import { PaperLanguage, languageOfPath } from "./paper-language";
import { SectionTabs } from "./sections";
import { countWords, mountToolbar, updateCompileModeLabels } from "./toolbar";
import { wireHostThemeToggle } from "./host-theme-fallback";
import { LeftOutLine } from "./left-out-line";
import { OlderTextLine } from "./earlier-text-line";
import { MobileLayout, compactPhoneEditor, isMobileViewport } from "./mobile";
import { PDFViewer } from "./pdf-viewer";
import { type AnnotationUIHandle, mountAnnotationUI } from "./annotation-ui";
import { CompileController } from "./compile";
import { InsertPanel, type InsertPaneId } from "./insert-panel";
import { DetailsPanel } from "./details-panel";
import { withoutTypedWord } from "./typed-word";
import { controlsTranslate } from "./controls-i18n";
import { registerCiteProviders } from "./cite-completion";
import { ClaimsTab } from "./claims-tab";
import { mountPdfMenu } from "./pdf-menu";
import { applyWriterThemes } from "./editor-theme";
import { wireFontZoom } from "./editor-font-zoom";
import { wireInsertDrop } from "./editor-insert-drop";
import { mountLinkToSource, revealClaim } from "./editor-claims";
import { wirePdfControls } from "./pdf-controls";
import { FileSaving } from "@scitex/sdk/ui/file-saving";
import "@scitex/sdk/ui/css/app/file-saving.css";
import { fileServer } from "./file-server";
import { ImportPaper, importPaperEntry, offerPapersThere } from "./import-paper";
import { importExportEntries } from "./import-export";
import { importPaperText } from "./import-paper-i18n";
import { showMissingParts } from "./missing-parts-banner";
import { FrontMatterForm } from "./front-matter-form";
import { PlainSection } from "./plain-section";

async function bootstrap(): Promise<void> {
  const root = document.querySelector<HTMLElement>(".writer-app");
  if (!root) {
    console.warn("[writer] .writer-app container not found — aborting init");
    return;
  }
  const documentType = root.querySelector<HTMLSelectElement>("#doc-type-select");
  if (documentType) {
    documentType.title = controlsTranslate("documentType");
    documentType.setAttribute("aria-label", controlsTranslate("documentType"));
  }

  // Host-injected theme row (hub global header on hub-served leaf pages):
  // wire it when the host bundle that owns it is absent, otherwise the row
  // is a dead button. No-op on standalone deployments (no such element).
  wireHostThemeToggle();

  // Monaco needs LaTeX registered before we create any editor
  const monaco = await waitForMonaco();
  registerLatexLanguage(monaco);
  registerCiteProviders(monaco);

  const editorContainer = root.querySelector<HTMLElement>("#editor-container");
  if (!editorContainer) return;

  // Replace the welcome message with the Monaco host
  editorContainer.innerHTML =
    '<div id="monaco-host" class="monaco-host"></div>';
  const host = editorContainer.querySelector<HTMLElement>("#monaco-host")!;

  const editor = new MonacoEditor({
    container: host,
    language: "latex",
    value: "% Loading…",
    lineNumbers: "on",
    wordWrap: "on",
    minimap: true,
    fontSize: 14,
    tabSize: 2,
  });
  await editor.initialize();
  let plain: PlainSection | null = null;
  // The shared editor starts with Emacs keys, where Ctrl+A goes to the start of
  // the line. In a text people expect it to select everything.
  editor.addKeybinding(monaco.KeyMod.CtrlCmd, monaco.KeyCode.KeyA, () => {
    const model = editor.getEditor()?.getModel();
    if (!model) return;
    // Not the LaTeX lines around the text while they are hidden.
    const own = plain?.shown;
    editor.getEditor()?.setSelection(
      own
        ? new monaco.Range(own.first, 1, own.last, model.getLineMaxColumn(own.last))
        : model.getFullModelRange(),
    );
  });

  // Force layout once after the shell has stabilised — automaticLayout
  // via ResizeObserver misses the initial container-size flip when
  // shell panes are hidden via CSS after Monaco init. Without this,
  // line numbers render at the wrong Y offset.
  requestAnimationFrame(() => {
    editor.getEditor()?.layout();
  });

  applyWriterThemes(editor);

  wireFontZoom(root, editorContainer);

  // Toolbar wiring
  const tabsEl = root.querySelector<HTMLElement>("#section-tabs");
  const mobileListEl = root.querySelector<HTMLElement>(
    "#writer-mobile-section-list",
  );
  const sections = tabsEl
    ? new SectionTabs(
        tabsEl,
        (section) => {
          void loadSection(section);
          // Tapping a file on a phone means "open it": the pane the writer
          // wanted is the editor, not the list they picked from.
          if (isMobileViewport()) mobile.setPane("editor");
        },
        { listContainer: mobileListEl ?? undefined },
      )
    : null;

  // PDF viewer + annotation UI (ADR 0001). The viewer produces marks into its
  // AnnotationStore; the UI (mode switch, domain buttons, comment box, voice,
  // markdown export) drives it and renders the comment thread. onAnnotate is
  // forwarded through a mutable handle so the two can be wired in either order.
  const pdfContainer = root.querySelector<HTMLElement>("#pdf-container");
  let annotationUI: AnnotationUIHandle | null = null;
  const pdf = pdfContainer
    ? new PDFViewer({
        container: pdfContainer,
        onAnnotate: (annotation) => annotationUI?.onAnnotate(annotation),
      })
    : null;
  pdf?.renderPlaceholder();

  const annotToolbar = root.querySelector<HTMLElement>("#annot-toolbar");
  const annotPanel = root.querySelector<HTMLElement>("#annot-panel");
  if (pdf && annotToolbar && annotPanel) {
    annotationUI = mountAnnotationUI({
      toolbar: annotToolbar,
      panel: annotPanel,
      controller: pdf,
      menu: {
        button: root.querySelector<HTMLButtonElement>("#btn-pdf-menu")!,
        list: root.querySelector<HTMLElement>("#pdf-menu-list")!,
      },
    });
  }

  // Details right panel (Hints / Compilation / Overleaf / Prism / Project /
  // Shortcuts). Hint rows with a source location become click-to-jump anchors:
  // file+line reveals the line in Monaco (switching sections if needed); page
  // scrolls the PDF viewer.
  const detailsEl = root.querySelector<HTMLElement>("#details-panel");
  importExportEntries.push(importPaperEntry());
  const details = detailsEl
    ? new DetailsPanel(detailsEl, {
        onJumpToLocation: (file, line) => {
          void jumpToSourceLocation(file, line);
        },
        onJumpToPage: (page) => {
          pdf?.goToPage(page);
        },
        onImportPaper: () => importPaper.open(),
      })
    : null;

  let olderText: OlderTextLine | null = null;
  // Compile controller — pushes lamp status into the Details panel so
  // Compilation-Preview / Compilation-Full show live status dots.
  const compile = pdf
    ? new CompileController({
        lamp: root.querySelector<HTMLElement>("#compile-lamp"),
        logContent: root.querySelector<HTMLElement>("#log-content"),
        logPanel: root.querySelector<HTMLElement>("#log-panel"),
        logTitle: root.querySelector<HTMLElement>("#log-title"),
        diagnosticsContent: root.querySelector<HTMLElement>("#log-diagnostics"),
        fullLogToggleBtn: root.querySelector<HTMLElement>("#btn-toggle-full-log"),
        onJumpToLocation: (file, line) => {
          void jumpToSourceLocation(file, line);
        },
        toggleLogBtn: root.querySelector<HTMLElement>("#btn-toggle-log"),
        closeLogBtn: root.querySelector<HTMLElement>("#btn-close-log"),
        compileBtn: root.querySelector<HTMLElement>("#btn-compile"),
        modeToggleBtn: root.querySelector<HTMLElement>("#btn-compile-mode"),
        modeButtons: Array.from(root.querySelectorAll<HTMLButtonElement>("[data-compile-mode]")),
        modeSelect: root.querySelector<HTMLSelectElement>("#compile-mode-select"),
        pdf,
        getSection: () => currentPath ? { path: currentPath, content: editor.getValue() } : null,
        getDocType: () =>
          root.querySelector<HTMLSelectElement>("#doc-type-select")?.value ||
          "manuscript",
        getLanguage: () => sections?.language ?? "",
        getLanguages: () => otherLanguages,
        beforeCompile: () => saving.settled(),
        showPdf: () => showPreviewView("pdf"),
        onOlder: (older) => olderText?.show(older),
        onStatusChange: (mode, status) => {
          details?.setCompileStatus(mode, status);
        },
      })
    : null;

  // Keyboard shortcut icon → reveal the panel, expand the Shortcuts section
  root
    .querySelector<HTMLElement>("#btn-show-shortcuts")
    ?.addEventListener("click", () => {
      detailsEl?.classList.remove("writer-panel-hidden");
      details?.openSection("shortcuts");
    });

  // Side panel toggle (manuscript/abstract toolbar row): the pane is dropped
  // by default — this button brings it back. Revealing also refreshes the
  // hints feed so a reopened panel never shows stale quiet.
  root
    .querySelector<HTMLElement>("#btn-toggle-panel")
    ?.addEventListener("click", () => {
      const hidden = detailsEl?.classList.toggle("writer-panel-hidden") ?? true;
      if (!hidden) void details?.refreshHints();
    });

  // Phone layout (<=768px): Files / Editor / PDF, one at a time. Built after
  // the viewer and the compile controller so a pane change can re-lay out
  // what they own. No bottom action bar: Save/Log/Compile live in the
  // toolbar row on every viewport, so there is nothing to forward here.
  const mobile = new MobileLayout(root, {
    onPaneChange: (pane) => {
      if (!isMobileViewport()) return;
      if (pane === "editor") {
        compactPhoneEditor(editor.getEditor());
        editor.getEditor()?.layout();
      }
      if (pane === "preview") pdf?.setFitWidth();
    },
  });

  // On a phone the editor and the PDF are separate panes: pressing Compile
  // shows the PDF pane, where the result appears when the compile finishes.
  root.querySelector<HTMLElement>("#btn-compile")?.addEventListener("click", () => {
    if (isMobileViewport()) mobile.setPane("preview");
  });

  wirePdfControls(root, {
    pdf,
    compile,
    getCurrentPath: () => currentPath,
  });

  const toolbar = mountToolbar(root, {
    onDocType: async (docType) => {
      if (!(await saving.leave())) {
        if (documentType) documentType.value = currentDocType;
        return;
      }
      currentDocType = docType;
      if (!(await sections?.load(docType))) saving.stay();
      insert?.invalidate(docType);
      void leftOut?.refresh(docType);
    },
    onFontSize: (size) => {
      editor.getEditor()?.updateOptions({ fontSize: size });
    },
    onTheme: () => {
      // scitex-ui's theme observer handles Monaco — nothing else needed
    },
  });

  // CCT4485: PDF ops live in the hamburger menu; shortcuts work globally.
  mountPdfMenu(root);

  // silence unused warnings until richer use later
  void compile;

  // Insert panel (cite/fig/table/history icon bar)
  const insertBar = root.querySelector<HTMLElement>("#insert-bar");
  const insertPanel = root.querySelector<HTMLElement>("#insert-panel");

  // Operator 2026-10-23: one switched large pane. The rail is the ONE
  // selector — PDF/Cite/Fig/Table/Collab/History all switch through
  // showPreviewView (PDF renders in #pdf-view, the rest in #insert-view;
  // no expand beside the editor). Claims stays as a secondary tab until
  // the live-paper example project lands. Re-clicking any active rail
  // icon returns to PDF.
  type PreviewView = "pdf" | "claims" | InsertPaneId;
  let previewView: PreviewView = "pdf";
  const previewViewId: Record<PreviewView, string> = {
    pdf: "pdf-view",
    claims: "claims-view",
    cite: "insert-view",
    fig: "insert-view",
    table: "insert-view",
    collab: "insert-view",
    history: "insert-view",
  };
  // Claims lazy-load state, assigned next to the ClaimsTab construction
  // below (single `let` pair — showPreviewView only *runs* on user clicks,
  // after full bootstrap, so no TDZ issue at runtime).
  let claimsLoaded = false;
  let claimsTab: ClaimsTab | null = null;
  function showPreviewView(view: PreviewView): void {
    previewView = view;
    // Claims lazy-load lives on the single choke point, not on a tab
    // element — the rail is the selector now. First open of the claims
    // view renders; later opens refresh only after a compile.
    if (view === "claims" && !claimsLoaded && claimsTab) {
      claimsLoaded = true;
      void claimsTab.render();
    }
    // Operator 2026-10-24: close FIRST. InsertPanel.close() strips .active
    // from every rail button, so running it after the toggles below wiped
    // the PDF highlight (pdf/claims never looked selected). Closing before
    // the toggles lets the .active assignment stick.
    if (view === "pdf" || view === "claims") insert?.close();
    root
      ?.querySelectorAll<HTMLElement>(".preview-view")
      .forEach((v) =>
        v.classList.toggle("active", v.id === previewViewId[view]),
      );
    root
      ?.querySelectorAll<HTMLElement>(".preview-tab")
      .forEach((t) =>
        t.classList.toggle(
          "active",
          (t as HTMLElement).dataset.view === view,
        ),
      );
    root
      ?.querySelectorAll<HTMLElement>(".insert-bar-btn")
      .forEach((b) =>
        b.classList.toggle("active", (b as HTMLElement).dataset.pane === view),
      );
  }
  let insert: InsertPanel | null = null;
  if (insertBar && insertPanel) {
    const panel = new InsertPanel({
          bar: insertBar,
          panel: insertPanel,
          getDocType: () =>
            root.querySelector<HTMLSelectElement>("#doc-type-select")?.value ||
            "manuscript",
          insertAtCursor: (snippet) => {
            const mEditor = editor.getEditor();
            if (!mEditor) return;
            const selection = mEditor.getSelection();
            const line = selection && mEditor.getModel()?.getLineContent(selection.startLineNumber);
            const before = line ? line.slice(0, selection.startColumn - 1) : "";
            mEditor.executeEdits("insert-panel", [
              {
                range: selection,
                text: withoutTypedWord(before, snippet),
                forceMoveMarkers: true,
              },
            ]);
            mEditor.focus();
          },
          onSelect: (pane) => {
            if (previewView === pane) {
              insert?.close();
              showPreviewView("pdf");
            } else {
              insert?.open(pane);
              showPreviewView(pane);
            }
          },
        });
    insert = panel;
    showPreviewView("pdf");
  }
  root
    ?.querySelectorAll<HTMLElement>('.preview-tab[data-view="claims"]')
    .forEach((t) =>
      t.addEventListener("click", () => showPreviewView("claims")),
    );

  wireInsertDrop(host, editor);

  // Declare state BEFORE any loadSection trigger (TDZ guard).
  let currentPath: string | null = null;
  let currentSection: SectionEntry | null = null;
  let paperLanguage: PaperLanguage | null = null;
  let otherLanguages: string[] = [];
  let currentDocType = documentType?.value || "manuscript";
  let sectionLoadSequence = 0;
  const frontMatter = new FrontMatterForm(editor, host);
  plain = new PlainSection(editor, host);
  /** Sections somebody has changed since the page was opened. */
  const written = new Set<string>();
  let lastState = "";
  const saving = new FileSaving({
    editor,
    before: editorContainer,
    server: fileServer,
    drafts: {
      // Browsers keep texts under this name: a new one would lose them.
      name: "writer-unsaved",
      person: PERSON,
      project: PROJECT_ID || PROJECT_DIR,
    },
    container: root,
    onState: (state) => {
      toolbar.setSavedStatus(state);
      if (state === "saved" && lastState === "saving") {
        if (currentPath) written.add(currentPath);
        compile?.textSaved();
      }
      lastState = state;
    },
    onCopied: async (path, open) => {
      await sections?.refresh(currentDocType);
      const copy = open && sections?.findByFile(path);
      if (copy && (await loadSection(copy))) sections?.markActive(copy);
    },
    onGone: async () => {
      await sections?.load(currentDocType);
    },
  });

  // A finished LaTeX paper: beside the sections, where a new project is empty.
  const importButton = root.querySelector<HTMLButtonElement>("#btn-import-paper");
  if (importButton) {
    importButton.title = importPaperText("buttonTitle");
    const label = importButton.querySelector("span");
    if (label) label.textContent = importPaperText("button");
    importButton.disabled = !PROJECT_DIR;
  }
  const importPaper = new ImportPaper({
    beforeImport: () => saving.leave(),
    afterImport: async (done) => {
      if (!done) {
        saving.stay();
        return;
      }
      if (documentType) documentType.value = "manuscript";
      currentDocType = "manuscript";
      if (!(await sections?.load(currentDocType))) saving.stay();
      insert?.invalidate(currentDocType);
      compile?.textSaved();
    },
    makePdf: () => {
      const mode = root.querySelector<HTMLSelectElement>("#compile-mode-select");
      if (mode) {
        mode.value = "full";
        mode.dispatchEvent(new Event("change", { bubbles: true }));
      }
      root.querySelector<HTMLElement>("#btn-compile")?.click();
    },
  });
  importButton?.addEventListener("click", () => importPaper.open());
  // A link of the host's file page names the paper: ?import_paper=<path>.
  const named = new URLSearchParams(window.location.search).get("import_paper");
  if (named && PROJECT_DIR) importPaper.open(named);
  else if (PROJECT_DIR)
    offerPapersThere(editorContainer, PROJECT_DIR, (path) => importPaper.open(path)).catch(
      (error) => console.error("[writer] papers in the project:", error),
    );

  // The sections that are not in the PDF yet, each a way to its text.
  const leftOut = pdfContainer
    ? new LeftOutLine(pdfContainer, (file) => void openFile(file))
    : null;
  if (pdfContainer)
    olderText = new OlderTextLine(pdfContainer, () => void compile?.remake());

  // Claims tab (Living Paper #133): render claim cards with verification
  // badges + DAG; clicking "Find in source" searches the current file for
  // \vclaim{<id>} and reveals that Monaco line. Assigned into the pair
  // declared next to showPreviewView above (single choke point).
  const claimsMount = root.querySelector<HTMLElement>("#claims-list");
  claimsTab = claimsMount
    ? new ClaimsTab({
        mount: claimsMount,
        onJumpToClaim: (claimId) => revealClaim(editor.getEditor(), claimId),
      })
    : null;

  // After compile, invalidate so the next claims-view open re-fetches, and
  // refresh the manuscript-hints feed (the compile just rewrote it).
  compile?.onAfterCompile?.(() => {
    if (claimsLoaded) void claimsTab?.refresh();
    void details?.refreshHints();
    insert?.invalidate(currentDocType);
    void leftOut?.refresh(currentDocType);
  });

  // Select a number -> right-click "Link to source" -> it becomes a claim.
  mountLinkToSource(editor.getEditor(), {
    getTexFile: () => currentPath,
    onLinked: () => {
      if (claimsLoaded) void claimsTab?.refresh();
    },
  });

  // Initial load: discover doc types then load the first section of the first type.
  // The shell declares data-project-dir="" when no project resolved (editor_page
  // renders project_dir only for a resolved project; api.ts PROJECT_DIR reads
  // the same dataset, default ""). With no declared project, initialize the
  // empty editor state WITHOUT asking project-info: the API genuinely 400s
  // there, and that outcome is expected, not an error. Only the automatic
  // project-dependent loads are gated; every handler below keeps running.
  // A declared project keeps the exact previous behavior, including the
  // console error on genuine failure.
  if (!PROJECT_DIR) {
    editor.setValue("");
  } else {
    let info: Awaited<ReturnType<typeof projectInfo>>;
    try {
      info = await projectInfo();
    } catch (err) {
      console.error("[writer] projectInfo failed", err);
      return;
    }
  if (info.compile_off) compile?.turnOff();
  showMissingParts(editorContainer, info.missing_parts);
  const initialDocType = info.doc_types[0] || "manuscript";
  const docSelect = root.querySelector<HTMLSelectElement>("#doc-type-select");
  if (docSelect) docSelect.value = initialDocType;
  currentDocType = initialDocType;
  void leftOut?.refresh(initialDocType).then(tellSample);
  if (tabsEl && sections && info.languages?.others.length) {
    const key = `writer-paper-language:${PROJECT_ID || PROJECT_DIR}`;
    paperLanguage = new PaperLanguage(tabsEl, info.languages, key, showLanguage);
    sections.language = paperLanguage.current;
    otherLanguages = info.languages.others;
  }
  if (compile && info.whole_pdfs?.includes(compile.paperName)) compile.openWithWholePaper();
  await sections?.load(initialDocType);
  // loadSection shows the whole paper, or a preview of the section when no
  // whole paper was made yet.
  }

  /** The open section in another language. False when the page stays. */
  async function showLanguage(language: string): Promise<boolean> {
    if (!sections || !(await saving.leave())) return false;
    const earlier = sections.language;
    const open = currentPath;
    sections.language = language;
    await sections.refresh(currentDocType);
    const same = open ? sections.sameSection(open) : null;
    if (!same) {
      if (!(await sections.load(currentDocType))) saving.stay();
      return true;
    }
    if (await loadSection(same)) {
      sections.markActive(same);
      return true;
    }
    sections.language = earlier;
    await sections.refresh(currentDocType);
    return false;
  }

  /** The section of a file, in the language the file is in. */
  async function sectionOfFile(file: string): Promise<SectionEntry | null> {
    const found = sections?.findByFile(file);
    if (found || !file.includes("/")) return found ?? null;
    if (!(await paperLanguage?.choose(languageOfPath(file)))) return null;
    return sections?.findByFile(file) ?? null;
  }

  /** True when the section is open now. */
  async function loadSection(section: SectionEntry): Promise<boolean> {
    const sequence = ++sectionLoadSequence;
    const left = await saving.leave();
    if (sequence !== sectionLoadSequence) return false;
    if (!left) {
      // The save on leaving was refused: the choice is made here first.
      if (currentSection) sections?.markActive(currentSection);
      return false;
    }
    currentPath = null;
    compile?.sectionPending();
    updateCompileModeLabels(root, section);
    try {
      await saving.open(section.path);
      if (sequence !== sectionLoadSequence) return false;
      currentPath = section.path;
      currentSection = section;
      frontMatter.opened(section.path);
      plain?.opened();
      tellSample();
      updateWordCount();
      const currentFileEl = root?.querySelector<HTMLElement>("#current-file");
      if (currentFileEl) currentFileEl.textContent = section.filename;
      void compile?.sectionChanged();
      return true;
    } catch (err) {
      console.error("[writer] loadSection failed", err);
      toolbar.setSavedStatus("error");
      return false;
    }
  }

  /** Says that the open text is only a sample, until somebody changes it. */
  function tellSample(): void {
    if (!currentPath || written.has(currentPath)) return;
    const open = currentPath;
    if (leftOut?.files.some((file) => sections?.findByFile(file)?.path === open))
      plain?.markSample();
  }

  // Reveal a hint's source location: switch to the section that owns the file
  // (if it differs from the open one and can be resolved), then reveal the
  // line in Monaco. Reuses the same reveal path as the Claims-tab jump.
  async function jumpToSourceLocation(
    file: string,
    line: number,
  ): Promise<void> {
    const mEditor = editor.getEditor();
    if (!mEditor) return;
    const match = await sectionOfFile(file);
    if (match && match.path !== currentPath) {
      if (!(await loadSection(match))) return;
      sections?.markActive(match);
    }
    plain?.reveal(line);
    mEditor.revealLineInCenter(line);
    mEditor.setPosition({ lineNumber: line, column: 1 });
    mEditor.focus();
  }

  async function openFile(file: string): Promise<void> {
    const section = await sectionOfFile(file);
    if (!section) return;
    if (section.path !== currentPath && (await loadSection(section))) {
      sections?.markActive(section);
    }
    if (isMobileViewport()) mobile.setPane("editor");
    editor.getEditor()?.focus();
  }

  function updateWordCount(): void {
    toolbar.setWordCount(countWords(editor.getValue()));
  }

  const mEditor = editor.getEditor();
  mEditor?.onDidChangeModelContent(updateWordCount);

  window.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "s") {
      event.preventDefault();
      saving.saveNow();
    }
  });

  // Shell sets body.no-transition to prevent FOUC jitter; it normally
  // strips the class after JS loads, but standalone mode doesn't run
  // that code path. Remove it on next paint so our curtain-slide
  // transitions (insert-panel, details-pane, theme icon rotate) can run.
  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      document.body.classList.remove("no-transition");
    });
  });
}

void bootstrap();
