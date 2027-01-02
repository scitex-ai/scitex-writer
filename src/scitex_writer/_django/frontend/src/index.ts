/**
 * SciTeX Writer — Monaco LaTeX editor with section navigation. Bundled by
 * Vite and loaded by `start.ts`, which is the script of `editor.html`.
 */

import { WholePaper } from "./whole-paper";
import {
  MonacoEditor,
  registerLatexLanguage,
  waitForMonaco,
} from "@scitex/sdk/ui/monaco-editor";

import {
  PERSON,
  PROJECT_DIR,
  PROJECT_ID,
  commentsAddress,
  listFigures,
  listTables,
  liveAddress,
  projectInfo,
  waitingTexts,
} from "./api";
import type { SectionEntry } from "./api";
import {
  PaperLanguage,
  askedByAddress,
  withPlace,
  languageOfPath,
  originalPath,
} from "./paper-language";
import {
  authorsOf,
  bothLanguages,
  languageInWords,
  paperLanguageText,
} from "./paper-language-i18n";
import { PaperLine, makeTranslation } from "./untranslated";
import { beginsWith, languageOfText } from "./file-server";
import { SectionTabs } from "./sections";
import { Approvals } from "./approvals";
import { openProposals } from "./proposals";
import { pageFor, sectionFor } from "./same-place";
import { mountProposalsInText } from "./mount-proposals-in-text";
import { SinceRead } from "./since-read";
import { mountToolbar } from "./toolbar";
import { wireHostThemeToggle } from "./host-theme-fallback";
import { LeftOutLine } from "./left-out-line";
import { OlderTextLine } from "./earlier-text-line";
import { MobileLayout, compactPhoneEditor, isMobileViewport } from "./mobile";
import { PhoneBars } from "./phone-bars";
import { PDFViewer } from "./pdf-viewer";
import { type AnnotationUIHandle, mountAnnotationUI } from "./annotation-ui";
import { CommentKeeping } from "./comment-keeping";
import { NewComments, SeenComments } from "./new-comments";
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
import { FileSaving } from "./file-saving";
import { ImportPaper, importPaperEntry, offerPapersThere } from "./import-paper";
import { importExportEntries } from "./import-export";
import { importPaperText } from "./import-paper-i18n";
import { isAway, pauseOrOnline, untilBack } from "./server-back";
import { keepPlace, lastPlace } from "./last-place";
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
  const wholePaper = new WholePaper(editorContainer);
  const sections = tabsEl
    ? new SectionTabs(
        tabsEl,
        (section) => {
          void loadSection(section).then((shown) => {
            if (shown && mobile.activePane === "preview") void pdfFollows();
          });
          // Tapping a file on a phone means "open it": the pane the writer
          // wanted is the editor, not the list they picked from.
          if (isMobileViewport()) mobile.setPane("editor");
        },
        {
          listContainer: mobileListEl ?? undefined,
          onWhole: (whole, chosenNow) => {
            if (whole) wholePaper.show(whole.title, whole.rows);
            else wholePaper.hide();
            if (!chosenNow) return;
            compile?.chooseWhole(whole !== null);
            if (whole && isMobileViewport()) mobile.setPane("preview");
          },
          onFailed: (error) => {
            saving.refused(error);
            void openWhenBack(error);
          },
        },
      )
    : null;

  // PDF viewer + annotation UI (ADR 0001). The viewer produces marks into its
  // AnnotationStore; the UI (mode switch, domain buttons, comment box, voice,
  // markdown export) drives it and renders the comment thread. onAnnotate is
  // forwarded through a mutable handle so the two can be wired in either order.
  const pdfContainer = root.querySelector<HTMLElement>("#pdf-container");
  let annotationUI: AnnotationUIHandle | null = null;
  let newComments: NewComments | null = null;
  const commentKeeping = new CommentKeeping(commentsAddress, (state) =>
    annotationUI?.setKeeping(state),
  );
  const pdf = pdfContainer
    ? new PDFViewer({
        container: pdfContainer,
        onAnnotate: (annotation) => annotationUI?.onAnnotate(annotation),
        keeping: commentKeeping,
        onComments: () => {
          annotationUI?.refresh();
          newComments?.set(pdf?.annotations() ?? []);
        },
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
      onPropose: (id) => {
        const thread = commentKeeping.keptThread(id);
        if (!thread) return false;
        showProposals(thread);
        return true;
      },
      menu: {
        button: root.querySelector<HTMLButtonElement>("#btn-pdf-menu")!,
        list: root.querySelector<HTMLElement>("#pdf-menu-list")!,
      },
    });
  }

  // What the others write beside the PDF, while somebody looks at this window.
  // One question at a time: a slow site is not asked again before it has answered.
  let askedAt = 0;
  const newerComments = async () => {
    if (document.visibilityState !== "visible" || Date.now() - askedAt < 20_000) return;
    askedAt = Date.now();
    await pdf?.refreshComments();
    askedAt = 0;
  };
  window.setInterval(newerComments, 3_000);
  document.addEventListener("visibilitychange", newerComments);

  // Details right panel (Hints / Compilation / Overleaf / Prism / Project /
  // Shortcuts). Hint rows with a source location become click-to-jump anchors:
  // file+line reveals the line in Monaco (switching sections if needed); page
  // scrolls the PDF viewer.
  const detailsEl = root.querySelector<HTMLElement>("#details-content");
  importExportEntries.push(importPaperEntry());
  const details = detailsEl
    ? new DetailsPanel(detailsEl, {
        onJumpToLocation: jumpToSourceLocation,
        onJumpToPage: (page) => {
          pdf?.goToPage(page);
        },
        onOpenRecord: () => root.querySelector<HTMLElement>("#btn-toggle-log")?.click(),
        paperFacts: async () => {
          const [info, figures, tables] = await Promise.all([
            projectInfo(),
            listFigures(currentDocType),
            listTables(currentDocType),
          ]);
          return {
            name: info.project_name,
            ...(sections?.together() ?? { sections: 0, length: "" }),
            figures: figures.figures.length,
            tables: tables.tables.length,
          };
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
        onJumpToLocation: jumpToSourceLocation,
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
        getLanguages: () => otherLanguages,
        beforeCompile: () => saving.settled(),
        showPdf: () => showPreviewView("pdf"),
        onOlder: (older) => olderText?.show(older),
        onStatusChange: (mode, status) => {
          details?.setCompileStatus(mode, status);
        },
      })
    : null;

  // Keyboard shortcuts: beside the title of the app where there is one.
  const shortcuts = root.querySelector<HTMLElement>("#btn-show-shortcuts");
  shortcuts?.addEventListener("click", () => {
    showPreviewView("details");
    details?.openSection("shortcuts");
  });
  const besideTitle = () => {
    const place = document.querySelector(".stx-app-header__actions");
    if (place && shortcuts) place.append(shortcuts);
  };
  if (document.readyState === "complete") besideTitle();
  else window.addEventListener("load", besideTitle);

  // Phone layout (<=768px): Files / Editor / PDF, one at a time. Built after
  // the viewer and the compile controller so a pane change can re-lay out
  // what they own. No bottom action bar: Save/Log/Compile live in the
  // toolbar row on every viewport, so there is nothing to forward here.
  const phoneBars = new PhoneBars(root, () => sections?.arrange());
  // After the bars: they write the words of their buttons anew.
  if (annotPanel) {
    newComments = new NewComments(
      new SeenComments(`writer-seen-comments:${PERSON}:${PROJECT_ID || PROJECT_DIR}`),
      root.querySelectorAll<HTMLElement>(
        '#writer-pane-switch [data-mobile-pane="preview"], #insert-bar [data-pane="pdf"]',
      ),
      annotPanel,
    );
  }
  const mobile = new MobileLayout(root, {
    onPaneChange: (pane) => {
      phoneBars.paneChanged(pane);
      if (!isMobileViewport()) {
        editor.getEditor()?.layout();
        return;
      }
      if (pane === "editor") {
        compactPhoneEditor(editor.getEditor());
        editor.getEditor()?.layout();
      }
      if (pane === "preview") pdf?.setFitWidth();
      if (pane === "details") void details?.shown();
    },
  });

  // The switch: the other side opens at the section that was read or edited.
  const pdfFollows = async () => {
    const path = currentPath;
    const places = (await pdf?.sectionPages()) ?? [];
    if (!pdf || !path || path !== currentPath || mobile.activePane !== "preview") return;
    const page = pageFor(places, path, pdf.pageShown);
    if (page !== null) pdf.goToPage(page);
  };
  const textFollows = async (page: number) => {
    const open = currentPath;
    const path = sectionFor((await pdf?.sectionPages()) ?? [], page, open);
    if (!path || open !== currentPath || mobile.activePane !== "editor") return;
    const section = sections?.at(path);
    if (section && (await loadSection(section))) sections?.markActive(section);
  };
  // Before the panes change places: a hidden PDF shows no page.
  root.querySelector("#writer-pane-switch")?.addEventListener(
    "click",
    (event) => {
      const button = (event.target as HTMLElement).closest<HTMLElement>("[data-mobile-pane]");
      const wanted = button?.dataset.mobilePane;
      if (!wanted || wanted === mobile.activePane) return;
      const page = pdf?.pageShown ?? 0;
      window.setTimeout(() => void (wanted === "preview" ? pdfFollows() : textFollows(page)));
    },
    true,
  );

  // On a phone the editor and the PDF are separate panes: pressing Compile
  // shows the PDF pane, where the result appears when the compile finishes.
  // The log stands over the text's own pane, not over the list it was asked in.
  root.querySelector<HTMLElement>("#btn-toggle-log")?.addEventListener("click", () => {
    if (isMobileViewport()) mobile.setPane("preview");
  });
  root.querySelector<HTMLElement>("#btn-compile")?.addEventListener("click", () => {
    if (isMobileViewport()) mobile.setPane("preview");
  });

  wirePdfControls(root, {
    pdf,
    compile,
    getCurrentPath: () => currentPath,
  });

  root
    .querySelector("#writer-mobile-panes [data-mobile-pane=files]")
    ?.addEventListener("click", () => void sections?.renew());

  const toolbar = mountToolbar(root, {
    onDocType: async (docType) => {
      if (!(await saving.leave())) {
        if (documentType) documentType.value = currentDocType;
        return;
      }
      if (sections && !(await sections.refresh(docType))) {
        if (documentType) documentType.value = currentDocType;
        saving.notOpened();
        await backToOpen();
        return;
      }
      currentDocType = docType;
      if (!sections?.openFirst() && !saving.stay()) {
        await backToOpen();
        return;
      }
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
    details: "details-panel",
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
    if (view === "pdf" || view === "claims" || view === "details") insert?.close();
    root?.querySelector(".writer-split")?.classList.toggle("shows-details", view === "details");
    if (view === "details") void details?.shown();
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
            if (!mEditor) return false;
            // Nothing is put into a text that is not on the screen.
            if (!isMobileViewport()) mobile.setPane("editor");
            const selection = mEditor.getSelection();
            const line = selection && mEditor.getModel()?.getLineContent(selection.startLineNumber);
            const before = line ? line.slice(0, selection.startColumn - 1) : "";
            const inserted = mEditor.executeEdits("insert-panel", [
              {
                range: selection,
                text: withoutTypedWord(before, snippet),
                forceMoveMarkers: true,
              },
            ]);
            mEditor.focus();
            return inserted;
          },
          renderHistory: (pane) => sinceRead.render(asHistory(pane), true),
          renderPeople: async (pane) => {
            const { renderPeople } = await import("./people");
            if (!pane.isConnected) return; // another one was opened meanwhile
            renderPeople(pane, {
              getDocType: () => currentDocType,
              renderApprovals: (box) => approvals.render(box),
            });
          },
          onSelect: (pane) => {
            if (previewView === pane) {
              insert?.close();
              showPreviewView("pdf");
            } else if (pane === "details") {
              showPreviewView("details");
            } else {
              insert?.open(pane);
              showPreviewView(pane);
            }
          },
        });
    insert = panel;
    showPreviewView("pdf");
    // The history opens in the place of the PDF: this is the way back on a phone.
    root
      .querySelector("#writer-pane-switch [data-mobile-pane=preview]")
      ?.addEventListener("click", () => showPreviewView("pdf"));
  }
  root
    ?.querySelectorAll<HTMLElement>('.preview-tab[data-view="claims"]')
    .forEach((t) =>
      t.addEventListener("click", () => showPreviewView("claims")),
    );

  wireInsertDrop(host, editor, {
    add: async (path) => (await insert?.addToPaper(path)) ?? null,
    onReadOnly: () => insert?.sayReadOnly(),
  });

  // Declare state BEFORE any loadSection trigger (TDZ guard).
  let currentPath: string | null = null;
  let currentSection: SectionEntry | null = null;
  /** The section somebody chose last, open or not. */
  let tried = "";
  let waitsForServer = false;
  let openFirst: () => Promise<void> = async () => {};
  /** The document `currentSection` is in. */
  let openDocType = "";
  let paperLanguage: PaperLanguage | null = null;
  let originalLanguage = "";
  /** Nobody edits the original here: it is shown only. */
  let originalIsKept = false;
  const showHistory = () => {
    insert?.open("history");
    showPreviewView("history");
    if (isMobileViewport()) mobile.setPane("preview", "more");
  };
  /** From the line above the text: straight to what is new. */
  const showNews = () => {
    showHistory();
    sinceRead.showNews();
  };
  const sinceRead = new SinceRead(editorContainer, showNews, {
    text: () => {
      const monaco = editor.getEditor();
      return !monaco || monaco.getRawOptions().readOnly ? null : editor.getValue();
    },
    replace: (text) => {
      const monaco = editor.getEditor();
      const model = monaco?.getModel();
      if (!monaco || !model) return false;
      // Only what differs: the cursors of others stay where they are.
      const now = editor.getValue();
      const shorter = Math.min(now.length, text.length);
      let start = 0;
      while (start < shorter && now[start] === text[start]) start += 1;
      let end = 0;
      while (end < shorter - start && now[now.length - 1 - end] === text[text.length - 1 - end]) end += 1;
      const from = model.getPositionAt(start);
      const to = model.getPositionAt(now.length - end);
      const range = {
        startLineNumber: from.lineNumber,
        startColumn: from.column,
        endLineNumber: to.lineNumber,
        endColumn: to.column,
      };
      monaco.pushUndoStop();
      const done = monaco.executeEdits("go-back", [{ range, text: text.slice(start, text.length - end) }]);
      monaco.pushUndoStop();
      return done;
    },
  });
  root.querySelector("#btn-what-changed")?.addEventListener("click", showHistory);
  const approvals = new Approvals(() => showProposals());

  function showProposals(thread = ""): void {
    const monaco = editor.getEditor();
    const model = monaco?.getModel();
    const selection = monaco?.getSelection();
    const selected = model && selection ? model.getValueInRange(selection) : "";
    const base = currentPath ? saving.proposalBase(currentPath) : undefined;
    const section = currentPath && base ? { path: currentPath, selected, base } : null;
    openProposals(section, thread, () => void inText.look(), (path) => {
      void openFile(path).then(() => inText.showFirst());
    });
  }
  const asHistory = (pane: HTMLElement): HTMLElement => {
    const changes = document.createElement("div");
    changes.className = "since-read-pane";
    pane.replaceChildren(changes);
    return changes;
  };
  root.querySelector("#btn-approve")?.addEventListener("click", () => {
    insert?.open("collab");
    showPreviewView("collab");
    if (isMobileViewport()) mobile.setPane("preview", "more");
  });
  const untranslated = new PaperLine("paper-language-line", editorContainer);
  const addressLine = new PaperLine("paper-address-line", editorContainer);
  let otherLanguages: string[] = [];
  let currentDocType = documentType?.value || "manuscript";
  let sectionLoadSequence = 0;
  /** Chosen, and not on the screen yet. */
  let openingPath: string | null = null;
  const frontMatter = new FrontMatterForm(editor, host);
  plain = new PlainSection(editor, host);
  /** Sections somebody has changed since the page was opened. */
  const written = new Set<string>();
  let lastState = "";
  const saving = new FileSaving({
    editor,
    before: editorContainer,
    onState: (state) => {
      toolbar.setSavedStatus(state);
      const wasSaving = lastState === "saving";
      lastState = state;
      if (state !== "saved") return;
      sections?.renewSoon();
      sinceRead.saved();
      if (!wasSaving) return;
      if (currentPath) written.add(currentPath);
      compile?.textSaved();
    },
    liveAddress,
    onCopied: async (path, open) => {
      await sections?.refresh(currentDocType);
      const copy = open && sections?.at(path);
      if (copy && (await loadSection(copy))) sections?.markActive(copy);
    },
    onGone: async () => {
      await sections?.load(currentDocType);
    },
    address: () => {
      const { href } = window.location;
      if (!currentSection) return href;
      const language = paperLanguage ? sections?.language || originalLanguage : "";
      const place = { section: currentSection.name, document: currentDocType, language };
      return withPlace(href, place);
    },
  });

  const inText = mountProposalsInText(
    editor, editorContainer, saving, (path) => currentPath === path && !openingPath,
  );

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
      sections?.chooseWhole();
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
      info = await untilBack(projectInfo, () => saving.serverAway(true));
      saving.serverAway(false);
    } catch (err) {
      console.error("[writer] projectInfo failed", err);
      return;
    }
  if (info.compile_off) compile?.turnOff();
  showMissingParts(editorContainer, info.missing_parts);
  const last = lastPlace();
  const initialDocType = info.doc_types.includes(last.docType)
    ? last.docType
    : info.doc_types[0] || "manuscript";
  const docSelect = root.querySelector<HTMLSelectElement>("#doc-type-select");
  if (docSelect) docSelect.value = initialDocType;
  currentDocType = initialDocType;
  if (sections) sections.original = info.languages?.original ?? "";
  const languageChoice = root.querySelector<HTMLSelectElement>("#paper-language-select");
  if (languageChoice && sections && info.languages?.others.length) {
    originalLanguage = info.languages.original;
    otherLanguages = info.languages.others;
    originalIsKept = info.languages.original_is_kept === true;
    paperLanguage = new PaperLanguage(languageChoice, info.languages, showLanguage);
  }
  const asked = askedByAddress(window.location.search);
  const notThere: string[] = [];
  if (asked.language) {
    const others = info.languages?.others ?? [];
    const original = info.languages?.original ?? "en";
    if (others.includes(asked.language)) paperLanguage?.show(asked.language);
    else if (asked.language === original) paperLanguage?.show("");
    else notThere.push(paperLanguageText("noLanguage", { name: asked.language }));
  }
  if (sections && paperLanguage) sections.language = paperLanguage.current;
  openFirst = async () => {
  const missing = [...notThere];
  // Somebody may have chosen another one while the server was away.
  if (sections && asked.section && !tried) {
    const named = info.doc_types.filter((docType) => docType === asked.document);
    const docType = await docTypeOf(asked.section, [...named, ...info.doc_types]);
    if (docType) currentDocType = docType;
    else missing.push(paperLanguageText("noSection", { name: asked.section }));
    if (docSelect) docSelect.value = currentDocType;
  }
  void leftOut?.refresh(currentDocType).then(tellSample);
  if (paperLanguage) compile?.showLanguage(sections?.language ?? "");
  if (compile) compile.byItself = info.whole_by_itself === true;
  if (compile && info.whole_pdfs?.includes(compile.paperName)) compile.openWithWholePaper();
  await sections?.load(currentDocType, tried || asked.section || last.section);
  if (missing.length)
    addressLine.show(missing.join(" "), "close", () => addressLine.hide());
  };
  await openFirst();
  // loadSection shows the whole paper, or a preview of the section when no
  // whole paper was made yet.
  }

  /** The server was away when the page opened. As soon as it answers, the text is there. */
  async function openWhenBack(error: unknown): Promise<void> {
    if (currentSection || waitsForServer || !isAway(error)) return;
    waitsForServer = true;
    saving.serverAway(true);
    await pauseOrOnline();
    try {
      await untilBack(projectInfo);
    } catch {
      return; // refused, and no longer away: the line says what is to be done
    } finally {
      waitsForServer = false;
    }
    if (currentSection) return;
    saving.serverAway(false);
    await openFirst();
  }

  /** The document that has the section an address names. */
  async function docTypeOf(section: string, docTypes: string[]): Promise<string | null> {
    for (const docType of docTypes) {
      await sections?.refresh(docType);
      if (sections?.named(section)) return docType;
    }
    return null;
  }

  /** A section without a text in the chosen language, and the way to one. */
  function offerTranslation(section: SectionEntry, language: string): void {
    const names = bothLanguages(language, originalLanguage);
    const make = async () => {
      const own = await makeTranslation(section.path, language, originalLanguage);
      if (sections?.language !== language || currentPath !== section.path) return;
      await sections.refresh(currentDocType);
      const made = sections.findByFile(own);
      if (made && (await loadSection(made))) sections.markActive(made);
    };
    untranslated.show(paperLanguageText("noText", names), "makeText", make, names);
  }

  /** The original that nobody edits by hand, and the way to the own text. */
  function sayOnlyShown(path: string): void {
    const own = authorsOf(originalLanguage);
    const show = (more: string) =>
      untranslated.show(
        paperLanguageText("onlyShown") + more,
        "toOwn",
        async () => void (await paperLanguage?.choose(own)),
        { language: languageInWords(own) },
      );
    show("");
    const sequence = sectionLoadSequence;
    void notInTheOriginal(path).then((more) => {
      if (more && sequence === sectionLoadSequence) show(more);
    });
  }

  /** Which languages were changed since the original was last brought in step. */
  async function notInTheOriginal(path: string): Promise<string> {
    try {
      const changed = (await waitingTexts()).waiting.filter(
        (one) => one.path === path && (one.side === "language" || one.side === "both"),
      );
      if (!changed.length) return "";
      const names = changed.map((one) => languageInWords(one.language));
      return paperLanguageText("notInYet", { languages: names.join(paperLanguageText("and")) });
    } catch (error) {
      console.error("[writer] what the original has not got", error);
      return "";
    }
  }

  /** The open section in another language. False when the page stays. */
  async function showLanguage(language: string): Promise<boolean> {
    // Before the wait: leaving calls off a section that is on its way.
    const open = openingPath ?? currentPath;
    if (!sections || !(await saving.leave())) return false;
    const earlier = sections.language;
    sections.language = language;
    if (!(await sections.refresh(currentDocType))) {
      sections.language = earlier;
      saving.notOpened();
      await backToOpen();
      return false;
    }
    const same = open ? sections.sameSection(open) : null;
    if (!same) {
      if (!(await sections.load(currentDocType)) && !saving.stay()) {
        sections.language = earlier;
        await sections.refresh(currentDocType);
        await backToOpen();
        return false;
      }
      return true;
    }
    if (await loadSection(same)) {
      sections.markActive(same, true);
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
    openingPath = section.path;
    tried = section.name;
    const opening = openSection(section);
    const mine = sectionLoadSequence;
    try {
      return await opening;
    } finally {
      if (mine === sectionLoadSequence) openingPath = null;
    }
  }

  async function openSection(section: SectionEntry): Promise<boolean> {
    const sequence = ++sectionLoadSequence;
    const left = await saving.leave();
    if (sequence !== sectionLoadSequence) return false;
    if (!left) {
      // The save on leaving was refused: the choice is made here first.
      if (currentSection) sections?.markActive(currentSection);
      return false;
    }
    currentPath = null;
    const language = sections?.language ?? "";
    const before = languageOfText.get(section.path) ?? "";
    let shown = false;
    try {
      setLanguageOf(section.path, language);
      if (section.begins) beginsWith.set(section.path, originalPath(section.path));
      const onlyShown = section.untranslated || (originalIsKept && !language);
      if (onlyShown) shown = await saving.showOnly(section.path);
      else shown = await saving.open(section.path);
      if (sequence !== sectionLoadSequence) return false;
      if (!shown) {
        setLanguageOf(section.path, before);
        await backToOpen();
        return false;
      }
      compile?.sectionPending();
      untranslated.hide();
      if (paperLanguage) compile?.showLanguage(language);
      if (section.untranslated) offerTranslation(section, language);
      else if (onlyShown) sayOnlyShown(section.path);
      currentPath = section.path;
      currentSection = section;
      openDocType = currentDocType;
      keepPlace({ docType: currentDocType, section: section.name });
      frontMatter.opened(section.path);
      void sinceRead.opened(section.path);
      inText.opened(section.path);
      sections?.typed(editor.getValue());
      plain?.opened();
      tellSample();
      void compile?.sectionChanged();
      return true;
    } catch (err) {
      console.error("[writer] loadSection failed", err);
      if (!shown) setLanguageOf(section.path, before);
      if (sequence === sectionLoadSequence) await backToOpen();
      void openWhenBack(err);
      return false;
    }
  }

  /** The original is also the text shown where a language has none. */
  function setLanguageOf(path: string, language: string): void {
    if (language) languageOfText.set(path, language);
    else languageOfText.delete(path);
  }

  /** Nothing else was opened: the names are again those of the text on the screen. */
  async function backToOpen(): Promise<void> {
    if (!currentSection) {
      toolbar.setSavedStatus("error");
      return;
    }
    currentPath = currentSection.path;
    if (openDocType !== currentDocType) {
      currentDocType = openDocType;
      if (documentType) documentType.value = openDocType;
      await sections?.refresh(openDocType);
    }
    sections?.markActive(currentSection);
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
  // False when the file is no section: a line of it is no line of the open text.
  async function jumpToSourceLocation(
    file: string,
    line: number,
  ): Promise<boolean> {
    const match = await sectionOfFile(file);
    if (!match) return false;
    const mEditor = editor.getEditor();
    if (!mEditor) return true;
    if (match.path !== currentPath) {
      // Refused: the page already says why, beside the text.
      if (!(await loadSection(match))) return true;
      sections?.markActive(match);
    }
    mobile.setPane("editor");
    plain?.reveal(line);
    mEditor.revealLineInCenter(line);
    mEditor.setPosition({ lineNumber: line, column: 1 });
    mEditor.focus();
    return true;
  }

  async function openFile(file: string): Promise<void> {
    const section = await sectionOfFile(file);
    if (!section) return;
    if (section.path !== currentPath && (await loadSection(section))) {
      sections?.markActive(section);
    }
    mobile.setPane("editor");
    editor.getEditor()?.focus();
  }

  const mEditor = editor.getEditor();
  // Counting reads the whole text: once for many letters, not once for each.
  let counting = 0;
  mEditor?.onDidChangeModelContent(() => {
    counting ||= window.setTimeout(() => {
      counting = 0;
      sections?.typed(editor.getValue());
    }, 200);
  });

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
