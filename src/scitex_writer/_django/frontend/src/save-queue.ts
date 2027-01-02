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
 * While somebody else is editing the file the server refuses every save. The
 * text is kept here, and the next flush after they ended saves it.
 *
 * No DOM and no network here: both are handed in, so the order of requests can
 * be tested with a slow or failing server.
 */

import type { Hold } from "./editing-now";
import { readOpenDraft } from "./read-open-draft";

/** A file as the server has it. `version` is an opaque word. */
export interface StoredFile {
  proposalBase?: string;
  content: string;
  version?: string;
  /** When it was written last, in milliseconds. */
  changedAt?: number;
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

/** Somebody else is editing the file now; nothing was written. */
export class FileInUseError extends Error {
  constructor(readonly hold: Hold) {
    super("Somebody else is editing the file");
    this.name = "FileInUseError";
  }
}

/** The server cannot write at all, and its `words` tell the person what to do. */
export class SaveRefusedError extends Error {
  constructor(readonly words: string) {
    super(words);
    this.name = "SaveRefusedError";
  }
}

export interface FileServer {
  /** The file now, or null when there is none. */
  read(path: string, withBase?: boolean): Promise<StoredFile | null>;
  /** Resolves with the new version. `version` "none" makes a new file. */
  save(path: string, content: string, version?: string): Promise<string | undefined>;
}

/** Text that is not on the server, kept in the browser. */
export interface Draft {
  text: string;
  /** The version the text is based on. */
  version?: string;
  /** Marks of the texts that were sent and may have arrived without an answer. */
  sent: string[];
  at: number;
  /** When a letter of it was typed last. */
  typedAt?: number;
  /** `version` is sure to be that one. An earlier build could name a later one. */
  sure?: boolean;
  /** The text of the file these words were written into. */
  began?: string;
  /** From an earlier build: words of a shared text (draft-store.ts sets them aside). */
  ask?: boolean;
}

/** A kept text and where it lies. */
export interface Found extends Draft {
  key: string;
}

export interface DraftStore {
  /** False when the browser did not take it. */
  keep(path: string, draft: Draft): boolean;
  /** Forget the own text, and the one that was taken. */
  drop(path: string): void;
  /** The own text, else the newest one whose page has ended. It stays where it is. */
  latest(path: string, ownOnly?: boolean): Promise<Found | null>;
  /** What other pages keep of this file, at this moment. */
  others(path: string): Found[];
  /** Forget exactly this text. What was typed under its key since then stays. */
  forget(found: Found): void;
  /** This page shows it now: it goes when the own one is kept or dropped. */
  take(path: string, found: Found): void;
  /** It does not go on from the file of now: the person is asked about it. */
  askAbout(path: string, found: Found): void;
}

export type SaveState = "saved" | "saving" | "error" | "changed";

export interface Conflict {
  /** The file is gone: deleted or renamed. */
  gone: boolean;
  changedBy: { kind?: string; name?: string };
  /** The own text is also kept in the browser. */
  kept: boolean;
  /** Words of an earlier visit are not in the text; saving goes on (kept-words.ts). */
  missed?: boolean;
  /** The kept text only lacks words that stand here, and nobody knows why. */
  shorter?: boolean;
  /** The own text was put together in the comparison; what it leaves out waits for the person. */
  compared?: boolean;
}

export interface SaveQueueEvents {
  onState(state: SaveState): void;
  /** The browser did not take a typed text: until it is saved it is only here. */
  onNotKept?(): void;
  onConflict(conflict: Conflict): void;
  /** A save was refused because somebody else is editing the file. */
  onHeld(hold: Hold): void;
  /** A save was refused, and only a person can change that. */
  onRefused?(words: string): void;
  /** False: nobody sees this page now, so it takes no kept text of another one. */
  isLookedAt?(): boolean;
  /** Show this newer text; nothing of the person's own is lost by it. */
  onNewerText(content: string): void;
}

export interface Opened {
  proposalBase?: string;
  content: string;
  /** Unsaved text from an earlier visit is shown instead of the file's. */
  restored: boolean;
}

interface OpenFile {
  path: string;
  version?: string;
  /** What the server holds, as far as this page knows. */
  saved: string;
  /** What the person sees. */
  text: string;
  /** Marks of what was sent without an answer, also by the page before this one. */
  sent: string[];
  typedAt?: number;
}

export const NO_FILE = "none";
const BUSY_TRIES = 5;
const BUSY_WAIT_MS = 1000;
/** A typed word is in the browser this soon: a killed page says no goodbye. */
export const KEEP_AFTER_MS = 150;
const REMEMBERED = 3;
const COPIES = 100;
const REFUSALS = 5;

export class SaveQueue {
  private file: OpenFile | null = null;
  private conflict: Conflict | null = null;
  private tail: Promise<unknown> = Promise.resolve();
  private waiting: Promise<void> | null = null;
  private keeping = false;
  /** The text from before the word that is being converted; null when none is. */
  private before: string | null = null;
  /** The browser took the text the last time it was asked to. */
  private keeps = true;
  /** Kept texts of other pages that the server had after they were kept. */
  private readonly onServer = new Map<string, Found>();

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

  /** The version the shown text is based on. */
  get version(): string | undefined {
    return this.file?.version;
  }

  /** Something is typed that the server does not have. */
  get unsaved(): boolean {
    return this.file !== null && this.isUnsaved(this.file, this.file.text);
  }

  /**
   * Read `path` and make it the open file. Rejects when it cannot be read; then
   * the one that was open stays open. `wanted` is asked before that one is put
   * away; null when `path` is not wanted any more.
   */
  open(path: string): Promise<Opened>;
  open(path: string, wanted: () => boolean | Promise<boolean>): Promise<Opened | null>;
  open(path: string, wanted: () => boolean | Promise<boolean> = () => true): Promise<Opened | null> {
    return this.serial(async () => {
      const theirs = await this.read(path, true);
      if (!theirs) throw new Error("File not found");
      const file: OpenFile = {
        path,
        version: theirs.version,
        saved: theirs.content,
        text: theirs.content,
        sent: [],
      };
      let draft = await this.missing(file);
      // Hidden meanwhile: only the own one counts.
      if (draft && !this.isLookedAt) draft = await this.missing(file);
      // Nothing is waited for after this: a key belongs to the file on the screen.
      if (!(await wanted())) return null;
      this.conflict = null;
      this.before = null;
      this.file = file;
      // The text of now is on the screen, whatever lies here: an older one over it
      // would take the words of others away with the next save.
      const restored = draft !== null && this.bring(file, draft);
      this.report();
      const { proposalBase } = theirs;
      return { content: file.text, restored, ...(proposalBase ? { proposalBase } : {}) };
    });
  }

  /**
   * Other pages of this person ended with texts of their own. The one that goes on
   * from the file of now is shown, and has to be saved; the others are asked about.
   * Null: nothing is shown, also while something here is not saved, a word is being
   * converted or nobody looks at this page.
   */
  offerNext(): Promise<string | null> {
    return this.serial(async () => {
      const file = this.file;
      const seen = new Set<string>();
      while (file && file === this.file && !this.conflict && !this.isBusy) {
        const draft = await this.missing(file, seen);
        // Typed or closed meanwhile: it stays where it is, for the next time.
        if (!draft || file !== this.file || this.isBusy) return null;
        if (!this.bring(file, draft)) continue;
        this.report();
        return file.text;
      }
      return null;
    });
  }

  private get isLookedAt(): boolean {
    return this.events.isLookedAt?.() ?? true;
  }

  /** Not now: another text would tear what is typed, or nobody would see it. */
  private get isBusy(): boolean {
    return this.unsaved || this.before !== null || !this.isLookedAt;
  }

  /** A kept text that did not reach the server. One that did is forgotten. */
  private async missing(file: OpenFile, seen = new Set<string>()): Promise<Found | null> {
    for (;;) {
      // Unseen, a page takes nothing of another one; its own text stays its own.
      const draft = await this.drafts.latest(file.path, !this.isLookedAt);
      // Again the same: this browser cannot forget it.
      if (!draft || seen.has(draft.key)) return null;
      seen.add(draft.key);
      if (!this.arrived(draft)) {
        if (draft.text !== file.saved) return draft;
        // The same text as here. Does the server have it now, too?
        const theirs = await this.read(file.path).catch(() => null);
        if (theirs?.content !== draft.text) return null; // `look` comes first
      }
      this.drafts.forget(draft);
    }
  }

  private arrived({ key, at, text }: Found): boolean {
    const there = this.onServer.get(key);
    return there?.at === at && there.text === text;
  }

  /**
   * A text that lay in the browser before the request, and that the server had
   * after it, arrived. One the server had some time earlier did not.
   */
  private confirm(lying: Found[], text: string): void {
    for (const draft of lying) if (draft.text === text) this.onServer.set(draft.key, draft);
  }

  private async read(path: string, withBase = false): Promise<StoredFile | null> {
    const lying = this.drafts.others(path);
    const theirs = await this.server.read(path, withBase);
    if (theirs) this.confirm(lying, theirs.content);
    return theirs;
  }

  /** False: the file is another one by now, and the person is asked. True: it only has to be saved. */
  private bring(file: OpenFile, draft: Found): boolean {
    const sent = draft.sent.map((one) => (IS_MARK.test(one) ? one : mark(one))); // whole texts: an earlier build
    const same =
      draft.sure === true &&
      file.version !== undefined &&
      (draft.version === file.version || sent.includes(mark(file.saved)));
    if (!same) {
      this.drafts.askAbout(file.path, draft);
      return false;
    }
    this.drafts.take(file.path, draft);
    file.text = draft.text;
    file.sent = sent;
    file.typedAt = draft.typedAt ?? draft.at;
    return true;
  }

  /** Nothing is open: what is typed now belongs to no file. */
  close(): void {
    this.file = null;
    this.conflict = null;
  }

  typed(text: string): void {
    const file = this.file;
    if (!file) return;
    if (text !== file.text) file.typedAt = this.now();
    file.text = text;
    if (this.conflict) {
      const kept = this.keep(file);
      if (kept === this.conflict.kept) return;
      this.conflict = { ...this.conflict, kept };
      this.events.onConflict(this.conflict);
    } else {
      this.report();
      void this.keepSoon();
    }
  }

  /**
   * The own text as the comparison has it. Their words are in it, so it goes on from
   * `began`, their text: from the older one those words would count as own, and come twice.
   */
  typedInComparison(text: string, began: string, compared = true): void {
    if (this.file && this.conflict) {
      this.file.saved = began;
      this.conflict = { ...this.conflict, compared };
    }
    this.typed(text);
  }

  /** Whether the own text was put together in the comparison, and is not saved. */
  get compared(): boolean {
    return this.conflict?.compared === true;
  }

  /** Counted from the first key that is not kept, not from the last one. */
  private async keepSoon(): Promise<void> {
    if (this.keeping) return;
    this.keeping = true;
    await this.wait(KEEP_AFTER_MS);
    this.keeping = false;
    if (!this.file || this.conflict) return;
    if (!this.unsaved) this.drafts.drop(this.file.path);
    else if (!this.keep(this.file)) this.events.onNotKept?.();
  }

  /**
   * Japanese input: a word is being converted. Half of one is not sent; what was
   * typed before it is. The browser keeps all of it: a long phrase can stand
   * there unconverted when the page is killed. Where it cannot, all of it is sent.
   */
  converts(now: boolean): void {
    this.before = now ? (this.file?.text ?? null) : null;
    this.keepUnsaved();
  }

  /** What is typed, without half a word. A phone converts Latin letters too: those are whole. */
  private finished(file: OpenFile): string {
    if (this.before === null || !this.keeps) return file.text;
    return HALF.test(added(this.before, file.text)) ? this.before : file.text;
  }

  /** A text that was sent without an answer can be on the server in place of `saved`. */
  private isUnsaved(file: OpenFile, text: string): boolean {
    return text !== file.saved || file.sent.length > 0;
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

  /**
   * Give what is typed and not saved to `take`, with the text it began from.
   * Nothing is open here when it was taken. Not while a save is on its way, or
   * may have arrived: then the same letters could come twice. Nor what the
   * person put together in the comparison: what it takes away is not decided.
   */
  handOver(take: (began: string, typed: string) => boolean): Promise<boolean> {
    return this.serial(() => {
      const file = this.file;
      if (!file || file.sent.length > 0 || this.conflict?.gone || this.compared) return false;
      if (!take(file.saved, file.text)) return false;
      this.drafts.drop(file.path);
      if (this.file === file) this.close();
      return true;
    });
  }

  /** When the own text was typed last, as far as this page knows. */
  get typedAt(): number | undefined {
    return this.file?.typedAt;
  }

  /** What the server holds, as far as this page knows. */
  get stored(): string {
    return this.file?.saved ?? "";
  }

  /** Has somebody else changed the file? Quiet when the server cannot say. */
  async look(): Promise<void> {
    await this.checkFile();
  }

  /** Refresh an opening, keeping typed text in the existing conflict flow. */
  refresh(wanted: () => boolean): Promise<boolean> {
    return this.checkFile(wanted);
  }

  private checkFile(wanted?: () => boolean): Promise<boolean> {
    return this.serial(async () => {
      const file = this.file;
      if (!file || this.conflict || (wanted ? !wanted() : file.version === undefined))
        return false;
      const theirs = await readOpenDraft(() => this.read(file.path));
      if (theirs === undefined || file !== this.file || (wanted && !wanted()))
        return false;
      if (theirs && file.version !== undefined && theirs.version === file.version) {
        // Nobody did. A save that failed earlier is due now.
      } else if (theirs && this.isOurs(file, theirs)) this.adopt(file, theirs);
      else if (theirs && file.text === file.saved) {
        // Not into a word that is being converted: the next look shows it.
        if (this.before !== null) return false;
        this.show(file, theirs);
      }
      else this.stop({}, theirs === null);
      await this.save();
      return !this.conflict;
    });
  }

  /** The server said which version it has: look when it is another one. */
  heardOf(version: string): Promise<void> {
    return this.serial(() => {
      const known = this.file?.version;
      // Not waited for: `look` takes its own turn after this one.
      if (known !== undefined && known !== version) void this.look();
    });
  }

  /**
   * Keep unsaved text in the browser, for example when the page is left.
   * False: there is unsaved text, and it could not be kept.
   */
  keepUnsaved(): boolean {
    return !this.file || !this.unsaved || this.keep(this.file);
  }

  /** The newest text on the server, for the comparison; null when it is gone. */
  theirs(): Promise<StoredFile | null> {
    return this.serial(async () => {
      if (!this.file) throw new Error("No file is open");
      const theirs = await this.read(this.file.path);
      if (!theirs) this.stop({}, true);
      return theirs;
    });
  }

  /**
   * After the comparison: save `text` in place of `theirs`. With `keepTheirs`
   * they are kept beside the file before that; when that fails, nothing is
   * saved. The copy's path, or nothing.
   */
  saveOn(theirs: StoredFile | null, text: string, keepTheirs = true): Promise<string> {
    return this.serial(async () => {
      const file = this.file;
      if (!file) return "";
      let copy = "";
      if (theirs && theirs.content !== text) {
        const now = await this.read(file.path);
        if (now?.content !== theirs.content) {
          // Changed once more, or gone: the person has not seen that yet.
          file.text = text;
          this.stop({}, !now);
          this.typedInComparison(text, theirs.content);
          return "";
        }
        if (keepTheirs) copy = await this.saveCopy(file.path, theirs.content);
      }
      this.holds(file, theirs ? theirs.content : "", theirs ? theirs.version : NO_FILE);
      this.before = null;
      file.text = text;
      file.sent = [];
      this.conflict = null;
      await this.save(theirs === null);
      return copy;
    });
  }

  /** Save the own text beside the file, then show theirs. The copy's path. */
  keepCopy(): Promise<string> {
    return this.serial(async () => {
      const file = this.file;
      if (!file) throw new Error("No file is open");
      const path = await this.saveCopy(file.path, file.text);
      const theirs = await this.read(file.path);
      if (theirs) this.show(file, theirs);
      else this.leave(file);
      return path;
    });
  }

  /** Save `text` beside the file `path`, whatever is open. The copy's path. */
  copyOf(path: string, text: string): Promise<string> {
    return this.serial(() => this.saveCopy(path, text));
  }

  /** Give up the own text and show theirs. False when the file is gone. */
  takeTheirs(): Promise<boolean> {
    return this.serial(async () => {
      const file = this.file;
      if (!file) return false;
      const theirs = await this.read(file.path);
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
    while (always || this.isUnsaved(file, this.finished(file))) {
      const unanswered = file.sent;
      const text = this.toSend(file);
      const lying = this.drafts.others(file.path);
      try {
        this.holds(file, text, await this.server.save(file.path, text, file.version));
        this.confirm(lying, text);
        file.sent = [];
        break;
      } catch (error) {
        // An answer that says no: it did not arrive.
        if (isRefusal(error)) file.sent = unanswered;
        if (error instanceof FileBusyError && ++busy < BUSY_TRIES) {
          await this.wait(BUSY_WAIT_MS);
        } else if (error instanceof FileChangedError) {
          const goOn = ++refusals < REFUSALS;
          if (!(await this.refused(file, text, error, goOn))) return;
          always = false;
        } else if (error instanceof FileInUseError) {
          this.keep(file);
          this.events.onState("changed");
          this.events.onHeld(error.hold);
          return;
        } else {
          this.keep(file);
          console.error("[writer] save failed", error);
          this.events.onState("error");
          if (error instanceof SaveRefusedError) this.events.onRefused?.(error.words);
          return;
        }
      }
    }
    // Text typed meanwhile stays unsaved until its own save, which is due.
    if (!this.isUnsaved(file, file.text)) this.drafts.drop(file.path);
    this.report();
  }

  /** From now on this text can arrive, also when the page ends before the answer. */
  private toSend(file: OpenFile): string {
    const { sent } = file;
    const text = this.finished(file);
    this.remember(file, text);
    // What is kept is longer, and has to know this one for its own.
    if (text === file.text || this.keep(file)) return text;
    file.sent = sent;
    this.remember(file, file.text);
    return file.text;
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
      theirs = await this.read(file.path);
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
      file.sent.includes(mark(theirs.content))
    );
  }

  /** The server holds a text of this page: go on from there. */
  private adopt(file: OpenFile, theirs: StoredFile): void {
    this.holds(file, theirs.content, theirs.version);
    file.sent = [];
    this.report();
  }

  /** The server confirmed this text. */
  private holds(file: OpenFile, text: string, version?: string): void {
    file.saved = text;
    file.version = version;
  }

  private remember(file: OpenFile, text: string): void {
    const sent = mark(text);
    if (file.sent.includes(sent)) return;
    file.sent = [...file.sent, sent].slice(-REMEMBERED);
  }

  /** Put the newer text in place of the shown one. */
  private show(file: OpenFile, theirs: StoredFile): void {
    this.conflict = null;
    this.before = null;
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
    this.keeps = this.drafts.keep(file.path, {
      text: file.text,
      version: file.version,
      began: file.saved,
      sent: file.sent,
      at: this.now(),
      typedAt: file.typedAt,
      sure: true,
    });
    return this.keeps;
  }

  private async saveCopy(beside: string, text: string): Promise<string> {
    const numbers = Array.from({ length: COPIES - 2 }, (_, at) => at + 2);
    // Every small number is taken: the time is one that is free.
    numbers.push(Number(new Date(this.now()).toISOString().replace(/\D/g, "").slice(0, 14)));
    for (const number of numbers) {
      const path = copyPath(beside, number);
      try {
        await this.server.save(path, text, NO_FILE);
        return path;
      } catch (error) {
        if (!(error instanceof FileChangedError)) throw error;
        // Taken. By this very text, when the answer to a first try was lost.
        const there = await this.server.read(path);
        if (there?.content === text) return path;
      }
    }
    throw new Error("No free name for the copy");
  }

  private report(): void {
    if (this.conflict) this.events.onState("changed");
    else this.events.onState(this.unsaved ? "saving" : "saved");
  }
}

/** The server said no: the text did not arrive. */
const isRefusal = (error: unknown): boolean =>
  [FileBusyError, FileChangedError, FileInUseError, SaveRefusedError].some((kind) => error instanceof kind);

const IS_MARK = /^#\d+-[0-9a-z]+-[0-9a-z]+$/;

/** Stands for a text without holding it: a long paper is not kept four times. */
function mark(text: string): string {
  let [a, b] = [0xdeadbeef, 0x41c6ce57];
  for (let i = 0; i < text.length; i++) {
    const letter = text.charCodeAt(i);
    a = Math.imul(a ^ letter, 2654435761);
    b = Math.imul(b ^ letter, 1597334677);
  }
  const mixed = [a ^ (b >>> 15), b ^ (a >>> 13)].map((half) => (half >>> 0).toString(36));
  return `#${text.length}-${mixed.join("-")}`;
}

/** Kana, Hangul, Bopomofo or Chinese characters: a word that is still being chosen. */
const HALF = /[\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Han}\p{Script=Hangul}\p{Script=Bopomofo}]/u;

/** What stands in `now` in place of a piece of `before`. */
function added(before: string, now: string): string {
  const most = Math.min(before.length, now.length);
  let start = 0;
  while (start < most && before[start] === now[start]) start++;
  let end = 0;
  while (end < most - start && before[before.length - 1 - end] === now[now.length - 1 - end]) end++;
  return now.slice(start, now.length - end);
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
