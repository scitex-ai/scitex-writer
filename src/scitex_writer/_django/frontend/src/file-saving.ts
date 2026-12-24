/**
 * Ties the save queue to the editor, the line above the text and the page:
 * when to save, when to look for a newer text, and what each choice does.
 */

import type { MonacoEditor } from "@scitex/sdk/ui/monaco-editor";
import { PERSON, PROJECT_DIR, PROJECT_ID } from "./api";
import { changedFileText as text } from "./changed-file-i18n";
import { ChangedFileLine } from "./changed-file-line";
import { compareTexts } from "./compare-texts";
import { BrowserDrafts, removeOldDrafts } from "./draft-store";
import { fileServer } from "./file-server";
import { SaveQueue, type SaveState } from "./save-queue";

const SAVE_DEBOUNCE_MS = 800;
const LOOK_AT_MOST_EVERY_MS = 2000;

export interface FileSavingDeps {
  editor: MonacoEditor;
  /** The line is put before this element. */
  before: HTMLElement;
  onState(state: SaveState): void;
  /** There is a new file `path` in the list; `open` it when the old one is gone. */
  onCopied(path: string, open: boolean): Promise<void>;
  /** The open file is gone, and the person gave up the own text. */
  onGone(): Promise<void>;
}

export class FileSaving {
  private readonly editor: MonacoEditor;
  private readonly line: ChangedFileLine;
  private readonly queue: SaveQueue;
  private timer: number | null = null;
  private showing = false;
  private lookedAt = 0;
  private opening = 0;
  /** What the line says when the newer text is shown. */
  private newerNotice = "";

  constructor(private readonly deps: FileSavingDeps) {
    this.editor = deps.editor;
    this.line = new ChangedFileLine({
      compare: () => this.compare(),
      keepCopy: () => this.keepCopy(),
      takeTheirs: () => this.takeTheirs(),
      saveAgain: () => this.saveAgain(),
    });
    deps.before.before(this.line.element);
    removeOldDrafts();
    this.queue = new SaveQueue(
      fileServer,
      new BrowserDrafts(PERSON, PROJECT_ID || PROJECT_DIR),
      {
        onState: (state) => deps.onState(state),
        onConflict: (conflict) => {
          this.stopTimer();
          this.line.showConflict(conflict);
        },
        onNewerText: (content) => {
          this.show(content, true);
          this.line.showNotice(this.newerNotice || text("newer"));
        },
      },
    );
    this.editor.getEditor()?.onDidChangeModelContent(() => this.typed());
    window.addEventListener("focus", () => this.look());
    window.addEventListener("pagehide", () => this.queue.keepUnsaved());
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") this.look();
      else this.leavePage();
    });
  }

  /**
   * Before another file is opened: save this one. False when it turns out just
   * now that somebody else changed it; then the page stays here.
   */
  async leave(): Promise<boolean> {
    const known = this.queue.inConflict;
    this.editor.setReadOnly(true); // what is typed now would be lost
    this.stopTimer();
    await this.queue.flush();
    if (!known && this.queue.inConflict) {
      this.stay();
      return false;
    }
    this.queue.keepUnsaved();
    return true;
  }

  /** No other file is opened after all. */
  stay(): void {
    this.editor.setReadOnly(false);
  }

  /** Show `path`. Rejects when it cannot be read; nothing is open then. */
  async open(path: string): Promise<void> {
    const opening = ++this.opening;
    this.line.hide();
    let opened;
    try {
      opened = await this.queue.open(path);
    } catch (error) {
      this.queue.close();
      throw error;
    }
    if (opening !== this.opening) return; // another one was chosen meanwhile
    this.show(opened.content, false);
    this.stay();
    if (opened.restored) {
      this.line.showNotice(text("restored"));
      void this.queue.flush();
    }
  }

  /** What was typed until now is saved, or known not to be. */
  async settled(): Promise<void> {
    this.stopTimer();
    if (this.queue.unsaved) await this.queue.flush();
  }

  /** Ctrl+S. */
  saveNow(): void {
    this.stopTimer();
    if (this.queue.unsaved) void this.queue.flush();
    else void this.queue.look();
  }

  private typed(): void {
    // Showing a file's own content is not an edit; saving it back rewrote the
    // file on every open.
    if (this.showing) return;
    this.queue.typed(this.editor.getValue());
    this.stopTimer();
    if (this.queue.inConflict) return;
    this.timer = window.setTimeout(() => {
      this.timer = null;
      void this.queue.flush();
    }, SAVE_DEBOUNCE_MS);
  }

  private look(): void {
    if (Date.now() - this.lookedAt < LOOK_AT_MOST_EVERY_MS) return;
    this.lookedAt = Date.now();
    void this.queue.look();
  }

  private leavePage(): void {
    this.queue.keepUnsaved();
    this.stopTimer();
    void this.queue.flush();
  }

  private async compare(): Promise<void> {
    const theirs = await this.queue.theirs();
    if (!theirs) return; // gone meanwhile, and the line says so
    const { mine, save } = await compareTexts(
      this.editor,
      theirs.content,
      this.editor.getValue(),
    );
    if (mine !== this.editor.getValue()) this.show(mine, true);
    this.queue.typed(mine);
    if (save) await this.settle(() => this.queue.saveOn(theirs, mine));
    else this.line.showAgain();
  }

  private async saveAgain(): Promise<void> {
    await this.settle(() => this.queue.saveOn(null, this.editor.getValue()));
  }

  /** Save after a decision; the line goes, unless it is refused again. */
  private async settle(save: () => Promise<void>): Promise<void> {
    await save();
    if (!this.queue.inConflict) this.line.hide();
  }

  private async keepCopy(): Promise<void> {
    await this.whileLocked(async () => {
      const named = (path: string) => ({ name: path.split("/").pop() || path });
      this.newerNotice = text("tookTheirs");
      const path = await this.queue.keepCopy();
      const gone = !this.queue.isOpen;
      this.line.showNotice(text(gone ? "copiedOnly" : "copied", named(path)));
      await this.deps.onCopied(path, gone);
    });
  }

  private async takeTheirs(): Promise<void> {
    await this.whileLocked(async () => {
      this.newerNotice = text("tookTheirs");
      if (await this.queue.takeTheirs()) return;
      this.line.hide();
      await this.deps.onGone();
    });
  }

  /** Nothing can be typed while the own text is put away. */
  private async whileLocked(action: () => Promise<void>): Promise<void> {
    this.editor.setReadOnly(true);
    try {
      await action();
    } finally {
      this.newerNotice = "";
      if (this.queue.isOpen) this.stay();
    }
  }

  private show(content: string, keepPlace: boolean): void {
    const monaco = this.editor.getEditor();
    const place = keepPlace ? monaco?.saveViewState() : null;
    this.showing = true;
    try {
      this.editor.setValue(content);
    } finally {
      this.showing = false;
    }
    if (place) monaco.restoreViewState(place);
  }

  private stopTimer(): void {
    if (this.timer !== null) window.clearTimeout(this.timer);
    this.timer = null;
  }
}
