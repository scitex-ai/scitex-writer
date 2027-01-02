/**
 * Compile workflow — selected-section snippet previews or explicit full jobs.
 * Status lamp (green/yellow/red), log drawer, preview-full toggle.
 */

import { HttpError, apiPost, apiGet } from "./api";
import {
  type CompileDiagnostics,
  type JumpToLocation,
  renderCompileDiagnostics,
} from "./compile-diagnostics";
import { diagnosticsTranslate as t } from "./compile-diagnostics-i18n";
import {
  TURNED_OFF,
  disableCompileControls,
  showTurnedOffNotice,
} from "./compile-off";
import {
  type CompileFailure,
  genericFailure,
  incompleteOutcome,
  onlyReads,
  requestFailure,
  worded,
} from "./compile-outcome";
import {
  type QueuePlace,
  askInTurn,
  localizePlaceFailure,
  showWaiting,
} from "./compile-place";
import type { PDFViewer } from "./pdf-viewer";
import { controlsTranslate } from "./controls-i18n";
import { isMobileViewport } from "./mobile";
import { phoneText } from "./phone-i18n";

export type CompileMode = "preview" | "full";
export type LampStatus = "idle" | "compiling" | "ok" | "warning" | "error";

export type { CompileFailure };
export { requestFailureHint } from "./compile-outcome";

/** The section-preview endpoint's answer (`handlers/preview.py`). */
interface PreviewResponse {
  success: boolean;
  preview_id: string;
  section_path: string;
  error?: string;
  log?: string;
  diagnostics?: CompileDiagnostics;
  failure?: CompileFailure | null;
}

interface CompileStatusResponse {
  compiling: boolean;
  result: {
    success?: boolean;
    error?: string;
    reason?: string;
    log?: string;
    diagnostics?: CompileDiagnostics;
  } | null;
  failure?: CompileFailure | null;
  /** Nobody waited for it any more. */
  called_off?: boolean;
  log: string;
  /** Where the paper, or a section preview, stands while it waits. */
  queue?: QueuePlace | null;
  preview_queue?: QueuePlace | null;
}

interface CompileOptions {
  lamp: HTMLElement | null;
  logContent: HTMLElement | null;
  logPanel: HTMLElement | null;
  logTitle?: HTMLElement | null;
  /** Persistent one-line outcome next to the lamp; clicking it opens the log. */
  statusText?: HTMLElement | null;
  diagnosticsContent?: HTMLElement | null;
  fullLogToggleBtn?: HTMLElement | null;
  /** Reveal a diagnostic's file:line in the editor. */
  onJumpToLocation?: JumpToLocation;
  toggleLogBtn: HTMLElement | null;
  closeLogBtn: HTMLElement | null;
  compileBtn: HTMLElement | null;
  modeToggleBtn: HTMLElement | null;
  /** Explicit choices share the same controller as the legacy toggle. */
  modeButtons?: HTMLButtonElement[];
  /** Quiet dropdown replacing the radiogroup (declutter mandate 2026-10-16). */
  modeSelect?: HTMLSelectElement | null;
  pdf: PDFViewer;
  /** Brings the PDF into view, whatever stands there. */
  showPdf?: () => void;
  /** Whether the PDF shown was made before the last change of the text. */
  onOlder?: (older: boolean) => void;
  getDocType: () => string;
  /** The languages the paper has besides the original's. */
  getLanguages?: () => string[];
  /** Saves what was typed; a compile of the whole paper waits for it. */
  beforeCompile?: () => Promise<void>;
  getSection: () => { path: string; content: string } | null;
  /** Optional observer — Details panel subscribes to live lamp state. */
  onStatusChange?: (mode: CompileMode, status: LampStatus) => void;
}

/** The server itself waits some seconds each time before it says that one is still ending. */
const ASKS_AGAIN = 20;
const ASK_AGAIN_MS = 500;
/** What a file of 00_shared goes into. */
const DOCUMENTS = ["manuscript", "supplementary", "revision"];

/** "manuscript" or "manuscript.ja". The answer to the reviewers has no translation. */
function nameOf(docType: string, language: string): string {
  return language && docType !== "revision" ? `${docType}.${language}` : docType;
}

/** The outcome line lives beside the lamp it explains; any host with a lamp gets one. */
function createStatusText(lamp: HTMLElement | null): HTMLElement | null {
  if (!lamp) return null;
  const el = document.createElement("button");
  el.type = "button";
  el.id = "compile-status-text";
  el.className = "compile-status-text u-hidden";
  el.setAttribute("role", "status");
  el.setAttribute("aria-live", "polite");
  lamp.insertAdjacentElement("afterend", el);
  return el;
}

/** What the pane says before the first PDF, as in `pdf-viewer.ts`. */
function noPdfYet(): { title: string; nextStep: string } {
  if (isMobileViewport()) return { title: phoneText("noPdf"), nextStep: phoneText("noPdfHint") };
  return { title: t("noPdf"), nextStep: t("noPdfHint") };
}

export class CompileController {
  private opts: CompileOptions;
  private mode: CompileMode = "preview";
  private polling: number | null = null;
  private status: LampStatus = "idle";
  private previewSequence = 0;
  /** The page opens with the whole paper that was made before. */
  private startsWhole = false;
  private showsWhole = false;
  private makesWhole = false;
  /** This server makes the PDF of the whole paper when that is chosen. */
  byItself = false;
  /** Nobody pressed a button for the one being made: a failure opens no log. */
  private quiet = false;
  /** Counts what was started here: an answer about an earlier one is dropped. */
  private turn = 0;
  private off = false;
  private shownLanguage = "";
  /** Kinds of document whose text was saved after their PDF was made. */
  private readonly olderPapers = new Set<string>();
  /** The one of them that is being made again; older still if that fails. */
  private beingRenewed = "";
  private paperShown = false;
  /** The text the shown preview of a section was made from. */
  private previewText: string | null = null;
  private afterCompileListeners: Array<(success: boolean) => void> = [];

  /** Subscribe to "compile finished" (success or error). */
  public onAfterCompile(cb: (success: boolean) => void): void {
    this.afterCompileListeners.push(cb);
  }

  constructor(opts: CompileOptions) {
    this.opts = { ...opts, statusText: opts.statusText ?? createStatusText(opts.lamp) };
    this.wireEvents();
    const { title, nextStep } = noPdfYet();
    this.opts.pdf.setEmptyText(title, nextStep);
    this.updateLamp("idle");
    this.updateModeButton();
  }

  private wireEvents(): void {
    this.opts.compileBtn?.addEventListener("click", () => void this.compile());
    this.opts.toggleLogBtn?.addEventListener("click", () => this.toggleLog());
    this.opts.closeLogBtn?.addEventListener("click", () =>
      this.setLogOpen(false),
    );
    this.opts.modeToggleBtn?.addEventListener("click", () => this.toggleMode());
    this.opts.modeSelect?.addEventListener("change", () => {
      const value = this.opts.modeSelect?.value;
      if (value === "preview" || value === "full") this.selectMode(value);
    });
    for (const button of this.opts.modeButtons ?? []) {
      button.addEventListener("click", () => {
        const mode = button.dataset.compileMode;
        if (mode === "preview" || mode === "full") this.selectMode(mode);
      });
      button.addEventListener("keydown", (event) => {
        if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"].includes(event.key)) return;
        if (this.status === "compiling") return;
        event.preventDefault();
        const mode = event.key === "Home" ? "preview" : event.key === "End" ? "full" : this.mode === "preview" ? "full" : "preview";
        this.selectMode(mode);
        this.opts.modeButtons?.find((choice) => choice.dataset.compileMode === mode)?.focus();
      });
    }
    this.opts.statusText?.addEventListener("click", () => {
      if (!this.off) this.setLogOpen(true);
    });
    this.opts.fullLogToggleBtn?.addEventListener("click", () =>
      this.setFullLogVisible(this.fullLogHidden()),
    );
    if (this.opts.logTitle) this.opts.logTitle.textContent = t("panelTitle");
    window.addEventListener("keydown", (event) => {
      if (
        (event.ctrlKey || event.metaKey) &&
        event.shiftKey &&
        event.key === "B"
      ) {
        event.preventDefault();
        void this.compile();
      }
    });
  }

  /**
   * An operator turned compiling off here. From now on nothing is compiled;
   * PDFs that exist are still shown. A page load asks the server again.
   */
  turnOff(): void {
    if (this.off) return;
    this.off = true;
    this.previewSequence += 1;
    this.opts.pdf.setEmptyText(t("turnedOffTitle"), t("turnedOffNextStep"));
    this.showDiagnostics(null, true);
    this.setLog("");
    this.setLogOpen(false);
    this.updateLamp("idle");
  }

  /**
   * The whole paper was made before: Writer opens with it. The preview of the
   * first section is only the title page, which looks like a lost paper.
   */
  openWithWholePaper(): void {
    this.startsWhole = true;
  }

  /** What the PDF is made of follows what is chosen in the list of sections. */
  chooseWhole(whole: boolean): void {
    const mode = whole ? "full" : "preview";
    if (mode === "preview" && this.mode === mode) return;
    // A preview on its way is no longer asked for; a whole paper goes on.
    this.previewSequence += 1;
    this.startsWhole = false;
    this.mode = mode;
    if (this.off) this.updateModeButton();
    else this.updateLamp(whole && this.makesWhole ? "compiling" : "idle");
    // A section shows its own PDF as soon as it is open.
    if (whole) void this.sectionChanged();
  }

  /** The whole document that belongs to the text shown, as its PDF is named. */
  get paperName(): string {
    return nameOf(this.opts.getDocType(), this.shownLanguage);
  }

  /** The language of the text shown; "" for the original. A running compile goes on. */
  showLanguage(language: string): void {
    if (language === this.shownLanguage) return;
    this.shownLanguage = language;
    this.previewSequence += 1;
    this.setLogOpen(false);
    this.updateLamp(this.status === "compiling" ? "compiling" : "idle");
  }

  async compile(): Promise<void> {
    if (this.off) return;
    if (this.mode === "preview") { await this.compilePreview(false); return; }
    if (this.makesWhole ? !this.quiet : this.status === "compiling") return;
    await this.makeWhole(false);
  }

  /** `quiet`: by itself, only if the paper changed, while this page is open. */
  private async makeWhole(quiet: boolean): Promise<void> {
    this.makesWhole = true;
    this.quiet = quiet;
    const turn = ++this.turn;
    if (this.polling) window.clearTimeout(this.polling);
    const paper = this.paperName;
    const [docType, language] = paper.split(".");
    this.putBack(); // the one this takes the place of was not made
    const say = (): void => {
      this.updateLamp("compiling");
      this.setLog("");
      this.showDiagnostics(null, true);
    };
    if (!quiet) {
      this.opts.showPdf?.();
      say();
    }
    try {
      await this.opts.beforeCompile?.();
      if (turn !== this.turn) return;
      // What is saved from here on is not in the PDF.
      this.beingRenewed = this.olderPapers.delete(paper) ? paper : "";
      const { effectivePdfDarkMode } = await import("./pdf-theme");
      const asked = {
        doc_type: docType,
        ...(language ? { language } : {}),
        draft: false,
        dark_mode: effectivePdfDarkMode(),
        ...(quiet ? { by_itself: true } : {}),
      };
      let status = "";
      for (let left = ASKS_AGAIN; ; left -= 1) {
        try {
          ({ status } = await apiPost<{ status: string }>("api/compile", asked));
          break;
        } catch (err) {
          // One made by itself was called off and has not ended yet.
          const ending = err instanceof HttpError && err.body.code === "making_way";
          if (!ending || !left) throw err;
          await new Promise((resolve) => window.setTimeout(resolve, ASK_AGAIN_MS));
          if (turn !== this.turn) return;
        }
      }
      if (turn !== this.turn) return; // the button was pressed meanwhile
      // Kept, or begun by somebody else: it may be without the last change.
      if (status === "kept" || status === "running" || status === "off") this.putBack();
      if (status === "kept" || status === "off") {
        this.makesWhole = false;
        this.reportOlder();
        return;
      }
      if (quiet && this.mode === "full") say();
      this.pollStatus(paper);
    } catch (err) {
      if (turn !== this.turn) return;
      this.makesWhole = false;
      this.putBack();
      if (quiet) this.reportOlder();
      else this.showRequestFailure(err);
    }
  }

  /** No new PDF came: the one shown is as old as before. */
  private putBack(): void {
    if (this.beingRenewed) this.olderPapers.add(this.beingRenewed);
    this.beingRenewed = "";
  }

  /** Makes again what is shown: the section, or the whole paper. */
  async remake(): Promise<void> {
    if (this.off) return;
    // The whole paper of before stands beside a section until that is compiled.
    if (this.showsWhole) this.mode = "full";
    await this.compile();
  }

  sectionPending(): void {
    this.previewSequence += 1;
    if (this.mode === "preview") {
      this.opts.pdf.clear();
      this.previewText = null;
      this.updateLamp("idle");
    }
  }

  get isSectionPreview(): boolean {
    return this.mode === "preview" && !this.showsWhole;
  }

  /** Section navigation replaces the preview; full mode retains its artifact. */
  async sectionChanged(): Promise<void> {
    if (this.startsWhole) {
      this.startsWhole = false;
      this.showsWhole = await this.loadPaper(this.paperName);
      this.reportOlder();
      if (this.showsWhole) return;
    }
    this.showsWhole = false;
    if (this.off) await this.showExistingPdf();
    else if (this.mode === "preview") await this.compilePreview(true);
    else {
      await this.loadPaper(this.paperName);
      if (this.byItself && this.mode === "full" && !this.makesWhole) await this.makeWhole(true);
    }
  }

  private async loadPaper(paper: string): Promise<boolean> {
    this.paperShown = await this.opts.pdf.load(paper);
    this.reportOlder();
    return this.paperShown;
  }

  /** The text was saved: what is shown beside it may be older now. */
  textSaved(): void {
    const path = this.opts.getSection()?.path ?? "";
    const [, translated, own] = /^languages\/([^/]+)\/(.*)$/.exec(path) ?? [, "", path];
    const documents = own!.startsWith("00_shared/") ? DOCUMENTS : [this.opts.getDocType()];
    // A translation shows the original's text where it has none of its own.
    const languages = translated ? [translated] : ["", ...(this.opts.getLanguages?.() ?? [])];
    for (const docType of documents)
      for (const language of languages) this.olderPapers.add(nameOf(docType, language));
    this.reportOlder();
  }

  private reportOlder(): void {
    let older = false;
    if (this.mode === "full" || this.showsWhole) {
      older = this.paperShown && this.olderPapers.has(this.paperName);
    } else if (this.previewText !== null) {
      // Not before: the page is still being built when this is made.
      const text = this.opts.getSection()?.content;
      older = text !== undefined && text !== this.previewText;
    }
    const said = older && !this.off && this.status !== "compiling";
    if (said && this.opts.statusText?.classList.contains("compile-status-ready")) this.showFailure(null);
    this.opts.onOlder?.(said);
  }

  /**
   * What an earlier compile left: the whole paper where that is the choice,
   * else the section's PDF, else the whole paper, else the notice.
   */
  private async showExistingPdf(): Promise<void> {
    const sequence = ++this.previewSequence;
    if (this.mode === "full" && (await this.opts.pdf.load(this.paperName))) return;
    if (sequence !== this.previewSequence) return;
    const section = this.opts.getSection();
    if (section) {
      const { effectivePdfDarkMode } = await import("./pdf-theme");
      const existing = await apiPost<PreviewResponse>("api/preview", {
        section_path: section.path, content: section.content,
        dark_mode: effectivePdfDarkMode(), existing_only: true,
      }).catch(() => null);
      if (sequence !== this.previewSequence) return;
      if (existing?.success) {
        this.mode = "preview";
        this.updateModeButton();
        await this.opts.pdf.loadPreview(existing.preview_id);
        return;
      }
    }
    this.mode = "full";
    this.updateModeButton();
    await this.opts.pdf.load(this.paperName);
  }

  /**
   * Compile the selected section. `automatic` previews (opening a section,
   * switching mode) report a failure beside the lamp but leave the log closed;
   * a preview the user asked for opens it.
   */
  private async compilePreview(automatic: boolean): Promise<void> {
    const section = this.opts.getSection();
    if (!section) return;
    const sequence = ++this.previewSequence;
    this.showsWhole = false;
    this.opts.pdf.clear();
    this.previewText = null;
    this.updateLamp("compiling");
    this.setLog("");
    try {
      const { effectivePdfDarkMode } = await import("./pdf-theme");
      const result = await askInTurn(
        () => apiPost<PreviewResponse>("api/preview", {
          section_path: section.path, content: section.content,
          dark_mode: effectivePdfDarkMode(),
        }),
        async () => (await apiGet<CompileStatusResponse>("api/compile/status")).preview_queue,
        this.opts.statusText,
        () => sequence === this.previewSequence,
      );
      if (sequence !== this.previewSequence || this.mode !== "preview" || this.opts.getSection()?.path !== section.path) return;
      if (result.failure?.reason === TURNED_OFF) {
        this.turnOff();
        await this.showExistingPdf();
        return;
      }
      if (!result.success) {
        this.showPreviewFailure(result, !automatic);
        return;
      }
      const loaded = await this.opts.pdf.loadPreview(result.preview_id);
      if (sequence !== this.previewSequence) return;
      if (!loaded) throw new Error("Section PDF could not be loaded");
      this.previewText = section.content;
      const incomplete = this.showSuccess(result.diagnostics);
      this.setLogOpen(incomplete && !automatic);
    } catch (err) {
      if (sequence !== this.previewSequence) return;
      if (onlyReads(err)) await this.showWholeToReader();
      if (sequence !== this.previewSequence) return;
      // The line above the text says it already; only who asked is answered.
      if (!onlyReads(err) || !automatic) this.showRequestFailure(err);
    }
  }

  /** Who may only read has no PDF made, and sees the whole paper as it was made last. */
  private async showWholeToReader(): Promise<void> {
    this.opts.pdf.setEmptyText(t("noPdf"), t("onlyReadsHint"));
    this.mode = "full";
    this.updateLamp("idle");
    await this.loadPaper(this.paperName);
  }

  /** The section compiled and failed: say why, from its own log. */
  private showPreviewFailure(result: PreviewResponse, openLog: boolean): void {
    const detail = result.error || "";
    const failure = result.failure ? localizePlaceFailure(worded(result.failure)) : genericFailure(undefined, detail);
    this.setLog(result.log || detail);
    this.updateLamp("error");
    this.showFailure(failure);
    this.showDiagnostics(result.diagnostics, false, failure);
    if (openLog) this.setLogOpen(true);
  }

  /** A compile request that never reached the engine still explains itself. */
  private showRequestFailure(err: unknown): void {
    const { failure, diagnostics } = requestFailure(err);
    this.setLog(String(err));
    this.updateLamp("error");
    this.showFailure(failure);
    this.showDiagnostics(diagnostics, false, failure);
    this.setLogOpen(true);
  }

  /** A PDF was made: green, or yellow with words when it lacks something. */
  private showSuccess(diagnostics: CompileDiagnostics | null | undefined): boolean {
    const missing = incompleteOutcome(diagnostics);
    this.updateLamp(missing ? "warning" : "ok");
    if (missing) this.showFailure(missing, true);
    this.showDiagnostics(diagnostics, true);
    return missing !== null;
  }

  private pollStatus(paper: string): void {
    if (this.polling) window.clearTimeout(this.polling);
    const turn = this.turn;
    const tick = async () => {
      try {
        const status =
          await apiGet<CompileStatusResponse>("api/compile/status");
        if (turn !== this.turn) return;
        const watched = this.mode === "full";
        if (watched) {
          if (status.log) this.setLog(status.log);
          showWaiting(this.opts.statusText, status.compiling ? status.queue : null);
        }
        if (status.compiling) {
          this.polling = window.setTimeout(tick, 800);
          return;
        }
        this.makesWhole = false;
        if (status.result?.success) this.beingRenewed = "";
        else this.putBack();
        if (status.called_off) {
          if (watched) this.updateLamp("idle");
          return;
        }
        if (!watched) {
          // A section is open meanwhile: the light and the log are its own.
          const made = status.result?.success ?? false;
          this.opts.onStatusChange?.("full", made ? "ok" : "error");
          for (const cb of this.afterCompileListeners) cb(made);
          return;
        }
        if (status.failure?.reason === TURNED_OFF) {
          this.turnOff();
          await this.showExistingPdf();
          return;
        }
        const success = status.result?.success ?? false;
        if (!status.log) {
          this.setLog(status.failure?.detail || status.result?.error || "");
        }
        const diagnostics = status.result?.diagnostics;
        if (success) {
          if (this.showSuccess(diagnostics) && !this.quiet) this.setLogOpen(true);
        } else {
          const failure = status.failure
            ? localizePlaceFailure(worded(status.failure))
            : genericFailure(status.result?.reason, status.result?.error || status.log || "");
          this.updateLamp("error");
          this.showFailure(failure);
          this.showDiagnostics(diagnostics, false, failure);
          if (!this.quiet) this.setLogOpen(true);
        }
        if (success && this.mode === "full" && this.paperName === paper) {
          const shown = await this.loadPaper(paper);
          if (shown && this.status === "ok") this.showReady();
        }
        for (const cb of this.afterCompileListeners) {
          try {
            cb(success);
          } catch (err) {
            console.error("[compile] afterCompile listener failed", err);
          }
        }
      } catch (err) {
        if (turn !== this.turn) return; // the button was pressed meanwhile
        this.makesWhole = false;
        this.putBack();
        if (this.mode === "full" && !this.quiet) this.showRequestFailure(err);
        else if (this.mode === "full") this.updateLamp("idle");
      }
    };
    this.polling = window.setTimeout(tick, 400);
  }

  private updateLamp(status: LampStatus): void {
    this.status = status;
    this.updateModeButton();
    if (status !== "error") this.showFailure(null);
    const lamp = this.opts.lamp;
    if (lamp) {
      lamp.className = `writer-lamp lamp-${status}`;
      const word = { compiling: "nowCompiling", ok: "lastOk", warning: "lastOk", error: "compileFailed", idle: null } as const;
      const said = word[status];
      lamp.title = said ? t(said) : "";
    }
    if (this.off) this.showFailure(null);
    this.opts.onStatusChange?.(this.mode, status);
    this.reportOlder();
  }

  /** The whole PDF is there and stands beside the text. */
  private showReady(): void {
    const el = this.opts.statusText;
    if (!el) return;
    el.textContent = t("ready");
    el.classList.add("compile-status-ready");
    el.classList.remove("u-hidden");
  }

  /**
   * Show (or clear) the persistent outcome line beside the lamp: the failure
   * title stays visible after the log panel is closed, so a red lamp is never
   * the only sign that a compile was refused or failed.
   */
  private showFailure(failure: CompileFailure | null, warning = false): void {
    const el = this.opts.statusText;
    if (this.off) {
      showTurnedOffNotice(this.opts.lamp, el ?? null);
      return;
    }
    el?.classList.remove("compile-status-notice", "compile-status-ready");
    if (failure) {
      if (this.opts.lamp) {
        this.opts.lamp.title = warning ? failure.title : `${t("compileFailed")}: ${failure.title}`;
      }
      if (!el) return;
      el.classList.toggle("compile-status-warning", warning);
      el.textContent = failure.title;
      el.title = `${failure.title}\n${t("hint")}: ${failure.next_step}`;
      el.dataset.reason = failure.reason;
      el.classList.remove("u-hidden");
      return;
    }
    if (!el) return;
    el.textContent = "";
    el.removeAttribute("title");
    delete el.dataset.reason;
    el.classList.add("u-hidden");
  }

  /** Render the diagnostics list; the raw log stays behind "Show full log". */
  private showDiagnostics(
    diagnostics: CompileDiagnostics | null | undefined,
    success: boolean,
    failure: CompileFailure | null = null,
  ): void {
    const container = this.opts.diagnosticsContent;
    if (!container) return;
    const shown = renderCompileDiagnostics(container, diagnostics, {
      success,
      onJump: this.opts.onJumpToLocation,
      failure,
    });
    container.classList.toggle("u-hidden", shown === 0);
    this.setFullLogVisible(shown === 0);
  }

  private fullLogHidden(): boolean {
    return this.opts.logContent?.classList.contains("u-hidden") ?? false;
  }

  private setFullLogVisible(visible: boolean): void {
    this.opts.logContent?.classList.toggle("u-hidden", !visible);
    const button = this.opts.fullLogToggleBtn;
    if (button) {
      button.textContent = visible ? t("hideFullLog") : t("showFullLog");
      button.setAttribute("aria-expanded", String(visible));
    }
  }

  private setLog(text: string): void {
    if (this.opts.logContent) this.opts.logContent.textContent = text;
  }

  private setLogOpen(open: boolean): void {
    this.opts.logPanel?.classList.toggle("u-hidden", !open);
  }

  private toggleLog(): void {
    if (!this.opts.logPanel) return;
    const isHidden = this.opts.logPanel.classList.contains("u-hidden");
    this.setLogOpen(isHidden);
  }

  private toggleMode(): void {
    this.selectMode(this.mode === "preview" ? "full" : "preview");
  }

  private selectMode(mode: CompileMode): void {
    // Keep the mode attributed to the in-flight compile until it completes.
    if (this.off || this.status === "compiling") return;
    this.previewSequence += 1;
    this.mode = mode;
    this.updateModeButton();
    void this.sectionChanged();
  }

  private updateModeButton(): void {
    const btn = this.opts.modeToggleBtn;
    if (btn) {
      btn.textContent = controlsTranslate(this.mode === "preview" ? "draft" : "full");
      btn.classList.toggle("active-full", this.mode === "full");
    }
    if (this.opts.modeSelect) {
      this.opts.modeSelect.value = this.mode;
      this.opts.modeSelect.disabled = this.status === "compiling";
    }
    for (const button of this.opts.modeButtons ?? []) {
      const active = button.dataset.compileMode === this.mode;
      button.textContent = controlsTranslate(button.dataset.compileMode === "preview" ? "draft" : "full");
      button.setAttribute("aria-checked", String(active));
      button.tabIndex = active ? 0 : -1;
      button.disabled = this.status === "compiling";
      button.closest("[role='radiogroup']")?.setAttribute("aria-label", controlsTranslate("compileMode"));
    }
    const { compileBtn, modeToggleBtn, modeSelect, modeButtons } = this.opts;
    const controls = [compileBtn, modeToggleBtn, modeSelect, ...(modeButtons ?? [])];
    if (this.off) disableCompileControls(controls);
  }
}
