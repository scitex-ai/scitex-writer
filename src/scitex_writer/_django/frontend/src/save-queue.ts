/**
 * Saving the open file without overwriting what somebody else changed.
 *
 * One request at a time: every save names the version the last answer gave, so
 * the person's own quick saves follow each other and never refuse each other.
 * The server refuses a save whose version is outdated; then saving stops and
 * the person decides (compare, keep a copy, take theirs).
 *
 * A save that got no answer (timeout, connection lost) may have arrived all
 * the same. Its text is remembered: when the server then refuses the next save
 * and holds exactly that text, the "somebody else" was this page, and saving
 * goes on.
 *
 * No DOM and no network here: both are handed in, so the order of requests can
 * be tested with a slow or failing server.
 */

/** A file as the server has it. `version` is an opaque word. */
export interface StoredFile {
  content: string;
  version?: string;
}

/** The server refused: the file has another version now. */
export class FileChangedError extends Error {
  constructor(readonly changedBy: { kind?: string; name?: string } = {}) {
    super("The file changed after it was opened");
    this.name = "FileChangedError";
  }
}

/** Another save of the same folder did not end in time; nothing was written. */
export class FileBusyError extends Error {
  constructor() {
    super("The file is being saved by somebody else");
    this.name = "FileBusyError";
  }
}

export interface FileServer {
  /** The file now, or null when there is none. */
  read(path: string): Promise<StoredFile | null>;
  /** Resolves with the new version. `version` "none" makes a new file. */
  save(path: string, content: string, version?: string): Promise<string | undefined>;
}

/** Text that is not on the server, kept in the browser. */
export interface Draft {
  text: string;
  /** The version the text is based on. */
  version?: string;
  /** Texts that were sent and got no answer. */
  sent: string[];
  at: number;
}

export interface DraftStore {
  /** False when the browser did not take it. */
  keep(path: string, draft: Draft): boolean;
  drop(path: string): void;
  latest(path: string): Draft | null;
}

export type SaveState = "saved" | "saving" | "error" | "changed";

export interface Conflict {
  /** The file is gone: deleted or renamed. */
  gone: boolean;
  changedBy: { kind?: string; name?: string };
  /** The own text is also kept in the browser. */
  kept: boolean;
}

export interface SaveQueueEvents {
  onState(state: SaveState): void;
  onConflict(conflict: Conflict): void;
  /** Show this newer text; nothing of the person's own is lost by it. */
  onNewerText(content: string): void;
}

export interface Opened {
  content: string;
  /** Unsaved text from an earlier visit is shown instead of the file's. */
  restored: boolean;
  conflict: boolean;
}

interface OpenFile {
  path: string;
  version?: string;
  /** What the server holds, as far as this page knows. */
  saved: string;
  /** What the person sees. */
  text: string;
  sent: string[];
}

export const NO_FILE = "none";
const BUSY_TRIES = 5;
const BUSY_WAIT_MS = 1000;
const REMEMBERED = 3;
const COPIES = 100;
const REFUSALS = 5;

export class SaveQueue {
  private file: OpenFile | null = null;
  private conflict: Conflict | null = null;
  private tail: Promise<unknown> = Promise.resolve();
  private waiting: Promise<void> | null = null;

  constructor(
    private readonly server: FileServer,
    private readonly drafts: DraftStore,
    private readonly events: SaveQueueEvents,
    private readonly wait: (ms: number) => Promise<void> = (ms) =>
      new Promise((resolve) => setTimeout(resolve, ms)),
    private readonly now: () => number = Date.now,
  ) {}

  get inConflict(): boolean {
    return this.conflict !== null;
  }

  get isOpen(): boolean {
    return this.file !== null;
  }

  /** Something is typed that the server does not have. */
  get unsaved(): boolean {
    return this.file !== null && this.file.text !== this.file.saved;
  }

  /** Read `path` and make it the open file. Rejects when it cannot be read. */
  open(path: string): Promise<Opened> {
    return this.serial(async () => {
      this.file = null;
      this.conflict = null;
      const theirs = await this.server.read(path);
      if (!theirs) throw new Error("File not found");
      const file: OpenFile = {
        path,
        version: theirs.version,
        saved: theirs.content,
        text: theirs.content,
        sent: [],
      };
      this.file = file;
      const draft = this.drafts.latest(path);
      if (!draft || draft.text === theirs.content) {
        this.drafts.drop(path);
        this.report();
        return { content: file.text, restored: false, conflict: false };
      }
      file.text = draft.text;
      const same =
        theirs.version !== undefined &&
        (draft.version === theirs.version || draft.sent.includes(theirs.content));
      if (!same) this.stop({});
      else this.report();
      return { content: file.text, restored: same, conflict: !same };
    });
  }

  /** Nothing is open: what is typed now belongs to no file. */
  close(): void {
    this.file = null;
    this.conflict = null;
  }

  typed(text: string): void {
    const file = this.file;
    if (!file) return;
    file.text = text;
    if (this.conflict) this.keep(file);
    else this.report();
  }

  /** Save what is typed, after the request that is on its way. */
  flush(): Promise<void> {
    this.waiting ??= this.serial(() => {
      // From here on the text is taken; what is typed later needs a new save.
      this.waiting = null;
      return this.save();
    });
    return this.waiting;
  }

  /** Has somebody else changed the file? Quiet when the server cannot say. */
  look(): Promise<void> {
    return this.serial(async () => {
      const file = this.file;
      if (!file || this.conflict || file.version === undefined) return;
      let theirs: StoredFile | null;
      try {
        theirs = await this.server.read(file.path);
      } catch {
        return;
      }
      if (file !== this.file) return;
      if (theirs && theirs.version === file.version) {
        // Nobody did. A save that failed earlier is due now.
      } else if (theirs && this.isOurs(file, theirs)) this.adopt(file, theirs);
      else if (theirs && file.text === file.saved) this.show(file, theirs);
      else this.stop({}, theirs === null);
      await this.save();
    });
  }

  /** Keep unsaved text in the browser, for example when the page is left. */
  keepUnsaved(): void {
    if (this.file && this.unsaved) this.keep(this.file);
  }

  /** The newest text on the server, for the comparison; null when it is gone. */
  theirs(): Promise<StoredFile | null> {
    return this.serial(async () => {
      if (!this.file) throw new Error("No file is open");
      const theirs = await this.server.read(this.file.path);
      if (!theirs) this.stop({}, true);
      return theirs;
    });
  }

  /** After the comparison: save `text`, which was put together from `theirs`. */
  saveOn(theirs: StoredFile | null, text: string): Promise<void> {
    return this.serial(async () => {
      const file = this.file;
      if (!file) return;
      file.version = theirs ? theirs.version : NO_FILE;
      file.saved = theirs ? theirs.content : "";
      file.text = text;
      file.sent = [];
      this.conflict = null;
      await this.save(theirs === null);
    });
  }

  /** Save the own text beside the file, then show theirs. The copy's path. */
  keepCopy(): Promise<string> {
    return this.serial(async () => {
      const file = this.file;
      if (!file) throw new Error("No file is open");
      const path = await this.saveCopy(file);
      const theirs = await this.server.read(file.path);
      if (theirs) this.show(file, theirs);
      else this.leave(file);
      return path;
    });
  }

  /** Give up the own text and show theirs. False when the file is gone. */
  takeTheirs(): Promise<boolean> {
    return this.serial(async () => {
      const file = this.file;
      if (!file) return false;
      const theirs = await this.server.read(file.path);
      if (theirs) this.show(file, theirs);
      else this.leave(file);
      return theirs !== null;
    });
  }

  // ------------------------------------------------------------- one at a time

  private serial<T>(task: () => T | Promise<T>): Promise<T> {
    const run = this.tail.then(task);
    this.tail = run.catch(() => undefined);
    return run;
  }

  private async save(always = false): Promise<void> {
    const file = this.file;
    if (!file || this.conflict) return;
    let busy = 0;
    let refusals = 0;
    while (always || file.text !== file.saved) {
      const text = file.text;
      try {
        file.version = await this.server.save(file.path, text, file.version);
        file.saved = text;
        file.sent = [];
        break;
      } catch (error) {
        if (error instanceof FileBusyError && ++busy < BUSY_TRIES) {
          await this.wait(BUSY_WAIT_MS);
        } else if (error instanceof FileChangedError) {
          const goOn = ++refusals < REFUSALS;
          if (!(await this.refused(file, text, error, goOn))) return;
          always = false;
        } else {
          if (!(error instanceof FileBusyError)) this.remember(file, text);
          this.keep(file);
          console.error("[writer] save failed", error);
          this.events.onState("error");
          return;
        }
      }
    }
    // Text typed meanwhile stays unsaved until its own save, which is due.
    if (file.text === file.saved) this.drafts.drop(file.path);
    this.report();
  }

  /** True when the refusal was about this page's own text and saving goes on. */
  private async refused(
    file: OpenFile,
    text: string,
    error: FileChangedError,
    goOn: boolean,
  ): Promise<boolean> {
    let theirs: StoredFile | null;
    try {
      theirs = await this.server.read(file.path);
    } catch {
      this.stop(error.changedBy);
      return false;
    }
    // The same version again: it was changed and changed back.
    if (
      goOn &&
      theirs &&
      (theirs.version === file.version ||
        theirs.content === text ||
        this.isOurs(file, theirs))
    ) {
      this.adopt(file, theirs);
      return true;
    }
    this.stop(error.changedBy, theirs === null);
    return false;
  }

  private isOurs(file: OpenFile, theirs: StoredFile): boolean {
    return (
      theirs.content === file.saved ||
      theirs.content === file.text ||
      file.sent.includes(theirs.content)
    );
  }

  /** The server holds a text of this page: go on from there. */
  private adopt(file: OpenFile, theirs: StoredFile): void {
    file.version = theirs.version;
    file.saved = theirs.content;
    file.sent = [];
    this.report();
  }

  private remember(file: OpenFile, text: string): void {
    if (file.sent.includes(text)) return;
    file.sent = [...file.sent, text].slice(-REMEMBERED);
  }

  /** Put the newer text in place of the shown one. */
  private show(file: OpenFile, theirs: StoredFile): void {
    this.conflict = null;
    file.text = theirs.content;
    this.adopt(file, theirs);
    this.drafts.drop(file.path);
    this.events.onNewerText(theirs.content);
  }

  /** The file is gone and the own text is safe or given up. */
  private leave(file: OpenFile): void {
    this.drafts.drop(file.path);
    this.close();
  }

  private stop(changedBy: Conflict["changedBy"], gone = false): void {
    if (!this.file) return;
    this.conflict = { gone, changedBy, kept: this.keep(this.file) };
    this.report();
    this.events.onConflict(this.conflict);
  }

  private keep(file: OpenFile): boolean {
    return this.drafts.keep(file.path, {
      text: file.text,
      version: file.version,
      sent: file.sent,
      at: this.now(),
    });
  }

  private async saveCopy(file: OpenFile): Promise<string> {
    for (let number = 2; number < COPIES; number++) {
      const path = copyPath(file.path, number);
      try {
        await this.server.save(path, file.text, NO_FILE);
        return path;
      } catch (error) {
        if (!(error instanceof FileChangedError)) throw error;
        // Taken. By this very text, when the answer to a first try was lost.
        const there = await this.server.read(path);
        if (there?.content === file.text) return path;
      }
    }
    throw new Error("No free name for the copy");
  }

  private report(): void {
    if (this.conflict) this.events.onState("changed");
    else this.events.onState(this.unsaved ? "saving" : "saved");
  }
}

/** "a/introduction.tex" -> "a/introduction (2).tex", as for uploads. */
export function copyPath(path: string, number: number): string {
  const slash = path.lastIndexOf("/") + 1;
  const name = path.slice(slash);
  const dot = name.lastIndexOf(".");
  const stem = dot > 0 ? name.slice(0, dot) : name;
  const ending = dot > 0 ? name.slice(dot) : "";
  return `${path.slice(0, slash)}${stem} (${number})${ending}`;
}
