/**
 * Ties the save queue and the hold to the editor, the lines above the text and
 * the page: when to save, when to look for a newer text or for somebody else
 * who is editing, and what each choice does.
 */

import type { MonacoEditor } from "@scitex/sdk/ui/monaco-editor";
import { BUILD, EARLIER_NAMES, HttpError, NAMES_KNOWN, PERSON, PROJECT_DIR, PROJECT_ID, keptText } from "./api";
import { changedFileText as text } from "./changed-file-i18n";
import { ChangedFileLine } from "./changed-file-line";
import { type AskedDraft, BrowserDrafts, bringOverDrafts, KEPT_FOR_MS, removeOldDrafts, sayItLives } from "./draft-store";
import { fileServer, holdServer } from "./file-server";
import { HoldKeeper } from "./editing-now";
import { InUseLine } from "./in-use-line";
import { LiveLine } from "./live-line";
import type { LiveState, LiveText } from "./live-text";
import { KeptElsewhere, type Elsewhere } from "./kept-elsewhere";
import { KEEP_AFTER_MS, NO_FILE, SaveQueue, type SaveState, type StoredFile } from "./save-queue";
import type { KeptWords } from "./kept-words";
import { settleDraft, SHARED_SAVE_MS } from "./settle-draft";
import { carried, changed, movedBy, oneChange, type Change } from "./typed-before";

const SAVE_DEBOUNCE_MS = 800;
const LOOK_AT_MOST_EVERY_MS = 2000;
const SIGN_EVERY_MS = 15000;
/** A page that was just loaded anew is seen as open for a moment longer. */
const ENDED_AFTER_MS = 1500;
/** A line that stood this long in front of the person was seen. */
const SEEN_AFTER_MS = 3000;
const JOIN_AGAIN_MS = 300;
const REOPEN_AFTER_MS = 300;
/** So long the words of the last visit may be on their way without a word about it. */
const BRINGING_MS = 3000;
/** The server saves a shared text at least this often: only then its words are missed. */
const MISSED_AFTER_MS = 7000;

export interface FileSavingDeps {
  editor: MonacoEditor;
  /** The line is put before this element. */
  before: HTMLElement;
  onState(state: SaveState | ""): void;
  /** There is a new file `path` in the list; `open` it when the old one is gone. */
  onCopied(path: string, open: boolean): Promise<void>;
  /** The open file is gone, and the person gave up the own text. */
  onGone(): Promise<void>;
  /** Where `path` is written by several at the same time; null when nowhere. */
  liveAddress?(path: string): string | null;
  /** The address of this page with what is open now. */
  address(): string;
}

/** For a line that only tells something. */
const nothing = async (): Promise<void> => undefined;
const noChoices = { compare: nothing, keepCopy: nothing, takeTheirs: nothing, saveAgain: nothing, failed: () => false };

interface SharedFallback {
  path: string;
  rejoin: boolean;
  denied?: boolean;
}

interface BetweenDraft {
  ended: string;
  kept: AskedDraft;
}

export class FileSaving {
  private readonly editor: MonacoEditor;
  private readonly line: ChangedFileLine;
  private readonly newPage: ChangedFileLine;
  private toldBuild = "";
  private readonly inUse: InUseLine;
  private readonly queue: SaveQueue;
  private readonly hold: HoldKeeper;
  private readonly drafts: BrowserDrafts;
  private readonly liveLine: LiveLine;
  /** The shared text the editor shows; the queue has no file then. */
  private live: LiveText | null = null;
  private liveState: LiveState = "saving";
  /** One that is not shown yet. */
  private joining: LiveText | null = null;
  private path = "";
  private mayWrite = true;
  /** The text on the screen is nowhere else, and cannot be saved. */
  private stranded = false;
  private warned = false;
  private locked = false;
  /** A text is only shown: nothing of it is saved or held. */
  private reading = false;
  /** The file is not there before the first save. */
  private begins = false;
  private othersHad = false;
  private timer: number | null = null;
  private showing = false;
  /** The kept text the line is about, and its name. */
  private kept = { name: "", text: null as string | null };
  /** The question about words of earlier visits. */
  private missed: KeptWords | null = null;
  /** Those that are in the shared text again, and not in the file yet. */
  private broughtIn: AskedDraft[] = [];
  /** The person has chosen, and only waits for the shared text. */
  private chosen = false;
  /** The page says that they are being brought. */
  private told = false;
  /** What the file had when the unsaved words of the shared text began. */
  private began: string | undefined;
  /** The shared text ended and its file is not open yet: the text of then, and what is typed since. */
  private between: BetweenDraft | null = null;
  private fallback: SharedFallback | null = null;
  /** Letters are being put together (Japanese input): the text is left as it is. */
  private composing = false;
  /** The person compares two texts or chooses one: nothing takes their place meanwhile. */
  private deciding = false;
  private lookedAt = 0;
  private readonly elsewhere: KeptElsewhere;
  /** The browser cannot keep the text: said once for each file. */
  private saidNotKept = false;
  /** The shared text is kept soon. */
  private keeping = false;
  /** The opening whose kept words are being looked at. */
  private asking = -1;
  private failed = false;
  /** The line says why nothing can be saved. */
  private saysRefused = false;
  private opening = 0;
  /** What the line says when the newer text is shown. */
  private newerNotice = "";

  constructor(private readonly deps: FileSavingDeps) {
    this.editor = deps.editor;
    this.line = new ChangedFileLine({
      compare: () => this.decide(() => this.compare()),
      keepCopy: () => this.decide(() => this.keepCopy()),
      takeTheirs: () => this.decide(() => this.takeTheirs()),
      saveAgain: () => this.decide(() => this.saveAgain()),
      failed: (error) => this.refused(error),
    });
    this.inUse = new InUseLine({
      takeOver: () => this.hold.takeOver(),
      keepCopy: () => this.decide(() => this.keepCopy()),
      signIn: () => {
        // The host asks to sign in, and comes back here. Text that this browser
        // cannot keep would be lost with the page: then sign in beside it.
        const address = deps.address();
        if (this.queue.keepUnsaved()) window.location.assign(address);
        else window.open(address, "_blank");
      },
    });
    this.newPage = new ChangedFileLine(noChoices);
    this.newPage.element.classList.add("new-page-line");
    deps.before.before(this.newPage.element, this.inUse.element, this.line.element);
    this.liveLine = new LiveLine(deps.before);
    bringOverDrafts(PERSON, EARLIER_NAMES);
    void removeOldDrafts();
    this.drafts = new BrowserDrafts(PERSON, PROJECT_ID || PROJECT_DIR, undefined, EARLIER_NAMES);
    sayItLives(this.drafts.page);
    this.elsewhere = new KeptElsewhere(this.drafts, fileServer);
    this.queue = new SaveQueue(
      fileServer,
      this.drafts,
      {
        onState: (state) => {
          const waits = state === "saving" && this.hold.other !== null;
          deps.onState(waits ? "changed" : state);
          if (state === "saved" && this.hold.cutOff) this.hold.hear();
          if (state === "saved" && this.saysRefused) {
            this.saysRefused = false;
            this.line.hide();
          }
          if (state === "saved" && this.begins && this.queue.version !== NO_FILE) {
            this.begins = false; // the first save made the file: now it can be shared
            void this.join(this.opening);
          }
          this.showHold();
          // The sign knows why, for example that the page is signed out.
          const fails = state === "error";
          if (fails && !this.failed) void this.sign();
          if (fails && !this.failed && !PERSON) this.line.showNotice(text("notKeptNow"));
          this.failed = fails;
        },
        onNotKept: () => this.notKept(),
        onHeld: (hold) => this.hold.refused(hold),
        onRefused: (words) => {
          this.saysRefused = true;
          this.line.showNotice(words, undefined, undefined, false);
        },
        isLookedAt: isVisible,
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
    this.hold = new HoldKeeper(holdServer, {
      onOther: (other) => this.heldBy(other !== null),
      onVersion: (version) => void this.queue.heardOf(version),
      onCutOff: () => this.showHold(),
      onBuild: (build) => this.serverHas(build),
    });
    this.editor.getEditor()?.onDidChangeModelContent(() => this.typed());
    this.editor.getEditor()?.onDidCompositionStart(() => this.converts(true));
    this.editor.getEditor()?.onDidCompositionEnd(() => this.converts(false));
    window.setInterval(() => {
      void this.sign();
      void this.offerNext();
    }, SIGN_EVERY_MS);
    window.addEventListener("focus", () => this.look());
    window.addEventListener("pagehide", () => {
      this.queue.keepUnsaved();
      this.keepShared();
      this.hold.end();
    });
    window.addEventListener("beforeunload", (event) => {
      if (this.stranded || this.live?.atRisk || !this.queue.keepUnsaved()) {
        event.preventDefault();
      }
    });
    document.addEventListener("visibilitychange", () => {
      if (isVisible()) {
        this.look();
        void this.offerNext();
      } else this.leavePage();
    });
  }

  /**
   * Before another file is opened: save this one. False when it turns out just
   * now that somebody else changed it, or that the text is on this screen only;
   * then the page stays here.
   */
  async leave(): Promise<boolean> {
    const known = this.queue.inConflict;
    this.lock(true); // what is typed now would be lost
    this.opening++; // one that is on its way is not wanted any more
    this.stopTimer();
    if (this.live) {
      await this.live.settled(SHARED_SAVE_MS);
      if (!this.keepShared()) return this.onlyHere();
      if (!this.stranded) return true; // it did not end just now
    }
    if (this.stranded && !this.warned) {
      // Told once more; whoever goes on after that has the text, or gives it up.
      this.warned = true;
      this.line.showNotice(text("onlyHere"));
      return false;
    }
    this.queue.converts(false); // the word stands as it is
    await this.queue.flush();
    if (!known && this.queue.inConflict) {
      this.stay();
      return false;
    }
    return this.queue.keepUnsaved() || this.onlyHere();
  }

  /** Told once for each build: who puts it off is not asked again. */
  private serverHas(build: string): void {
    if (!BUILD || build === BUILD || build === this.toldBuild) return;
    this.toldBuild = build;
    this.newPage.showNotice(text("newerPage"), () => void this.loadAgain(), "loadAgain");
  }

  /** As before another file is opened: only when the text is saved, or kept here. */
  private async loadAgain(): Promise<void> {
    if (await this.leave()) window.location.reload();
    this.stay(); // also when the browser asks, and the person stays
  }

  /** Neither the server nor this browser has the text: nobody leaves it by a click. */
  private onlyHere(): false {
    this.stay();
    if (this.queue.inConflict) this.line.showAgain(); // it says so, and offers a way
    else this.line.showNotice(text("onlyHere"));
    return false;
  }

  /** Stay with this section. False while it still needs recovery. */
  stay(): boolean {
    const recovering = this.stranded || this.fallback !== null;
    this.lock(recovering);
    if (this.fallback) this.offerReopen(this.fallback, this.opening);
    return !recovering;
  }

  /**
   * Show `path`. Rejects when it cannot be read; the page stays with what is
   * open then. False when it is not wanted any more, and was not shown.
   */
  private openedProposal?: { path: string; base: string };

  proposalBase(path: string): string | undefined {
    return this.openedProposal?.path === path ? this.openedProposal.base : undefined;
  }

  async open(path: string, together = true, recovering = false): Promise<boolean> {
    const opening = ++this.opening;
    // The same file again: who types goes on where they were.
    const again = path === this.path && !this.reading;
    let between: BetweenDraft | null = null;
    let opened;
    try {
      opened = await this.queue.open(path, async () => {
        // A word that is being converted is not torn; it is kept meanwhile.
        while (this.between && this.composing && opening === this.opening)
          await new Promise((resolve) => setTimeout(resolve, JOIN_AGAIN_MS));
        const living = await this.drafts.livingNow();
        if (opening !== this.opening || (recovering && this.stranded)) return false;
        between = again ? this.between : null;
        this.put();
        this.path = path;
        this.drafts.setAside(path, living, { own: true, alone: false });
        return true;
      });
    } catch (error) {
      if (opening === this.opening && !recovering) this.notOpened(error);
      throw error;
    }
    if (!opened) return false;
    this.reading = false;
    this.saidNotKept = false;
    // Always: the text on the screen is the one of the file that is saved.
    if (between) this.showWithTyped(opened.content, between);
    else this.show(opened.content, again);
    if (opening !== this.opening) return true;
    if (opened.proposalBase) this.openedProposal = { path, base: opened.proposalBase };
    this.stay();
    void this.hold.open(path);
    if (opened.restored) {
      this.line.showNotice(text("restored"));
      void this.queue.flush().then(() => this.offerNext());
    }
    window.setTimeout(() => void this.offerNext(), ENDED_AFTER_MS);
    if (!NAMES_KNOWN) this.line.showNotice(text("keepsNothing"));
    this.begins = this.queue.version === NO_FILE;
    void this.askAboutKept(opening, together);
    if (together && !this.begins) void this.join(opening);
    return true;
  }

  /**
   * From alone to together. The file is open as always; when the server has a
   * shared text of it, that takes its place as soon as it has what this page
   * saved. What was typed meanwhile goes into it; when others changed the same
   * words, it stays here and the person decides.
   */
  private async join(opening: number): Promise<void> {
    const address = this.deps.liveAddress?.(this.path);
    // Two kinds of line ends in one text: the places would not be the same.
    if (!address || this.editor.getValue().includes("\r")) return;
    const { LiveText } = await import("./live-text");
    if (opening !== this.opening || this.live) return;
    this.joining?.stop();
    this.mayWrite = true;
    const live: LiveText = new LiveText(address, {
      onState: (state) => this.sharedIs(live, state),
      onWriters: (writers, own) => this.live === live && this.liveLine.show(writers, own),
      onRight: (mayWrite) => {
        this.mayWrite = mayWrite;
        this.lock(this.locked);
      },
      onCopy: () => void this.showCopy(live),
      onEnd: (again) => void this.goOnAlone(live, again),
    });
    this.joining = live;
    const goesOn = () => opening === this.opening && this.joining === live && !live.ended;
    this.told = false;
    window.setTimeout(() => {
      const waits = goesOn() && !live.versions.size && this.drafts.asked(this.path).length > 0;
      this.told = waits && !this.queue.inConflict;
      if (this.told) this.line.showNotice(text("bringing"));
    }, BRINGING_MS);
    await live.ready;
    // Who is choosing about these words has the say: they must not come twice.
    while (goesOn() && (this.composing || this.deciding)) await new Promise((resolve) => setTimeout(resolve, JOIN_AGAIN_MS));
    // The page before this one has ended by now, if this one was loaded anew.
    if (goesOn()) await this.setEndedAside(true);
    if (goesOn()) this.bringIn(live);
    if (this.told && !this.queue.inConflict) this.line.hide();
    this.told = false;
    while (goesOn()) {
      if (this.waits) {
        await new Promise((resolve) => setTimeout(resolve, JOIN_AGAIN_MS));
        continue;
      }
      if (this.queue.unsaved) {
        const taken = await this.queue.handOver((began, typed) => {
          if (!goesOn() || this.waits || !this.mayWrite) return false;
          return this.bringAlong(live, began, typed);
        });
        if (taken) return;
        if (this.waits) continue;
        if (this.queue.inConflict) break;
        if (!goesOn()) break;
      }
      const { version } = this.queue;
      if (!this.queue.unsaved && version !== undefined && live.versions.has(version)) {
        this.showShared(live);
        return;
      }
      if (!this.queue.unsaved) void this.queue.look();
      await new Promise((resolve) => setTimeout(resolve, JOIN_AGAIN_MS));
    }
    live.stop();
    if (this.joining !== live) return; // another one joins, or this one is shown
    this.joining = null;
  }

  /** The shared text does not take the place of this one while something is put together or chosen. */
  private get waits(): boolean {
    return this.composing || (this.deciding && !this.chosen);
  }

  /** Kept letters that are on their way come with the shared text: put in before that, they came twice. */
  private async arrived(): Promise<boolean> {
    const { joining } = this;
    if (!joining || !this.broughtIn.length) return true;
    const until = Date.now() + SHARED_SAVE_MS;
    this.chosen = true;
    try {
      while (this.joining === joining && Date.now() < until) await new Promise((resolve) => setTimeout(resolve, JOIN_AGAIN_MS));
    } finally {
      this.chosen = false;
    }
    return this.joining !== joining;
  }

  /** Words of earlier visits go into the same room letter by letter; about others the person is asked. */
  private bringIn(live: LiveText, began?: string): void {
    this.began = began;
    if (!this.mayWrite) return;
    const kept = this.drafts.asked(this.path);
    this.broughtIn = kept.filter(({ room, state }) => room && state && live.takeUp({ room, state }));
    if (this.broughtIn.length === 1) this.began = this.broughtIn[0].began;
    if (this.missed && !this.broughtIn.length) this.missed.askFrom = 0;
  }

  /** Words of earlier visits lie here: watch whether they come, and ask about what does not. */
  private async askAboutKept(opening: number, together = true): Promise<void> {
    const { path } = this;
    if (!this.drafts.asked(path).length || this.asking === opening || (this.missed && !this.missed.ended)) return;
    this.asking = opening;
    // The server saves a shared text now and then: words of one may still come.
    const mayCome = together && this.drafts.asked(path).some(({ room }) => room);
    const askFrom = Date.now() + (mayCome ? MISSED_AFTER_MS : 0);
    const [{ KeptWords }, { compareTexts }] = await Promise.all([import("./kept-words"), import("./compare-texts")]).finally(
      () => this.asking === opening && (this.asking = -1),
    );
    if (opening !== this.opening) return;
    const page = {
      now: () => this.editor.getValue().replace(/\r\n/g, "\n"),
      stored: () => (this.live ? (this.live.unsaved ? null : this.live.content) : this.queue.stored),
      look: () => this.queue.look(),
      free: () => !this.composing && !this.deciding,
      decide: async (action: () => Promise<void>) => {
        if (this.deciding) return;
        this.deciding = true;
        try {
          await action();
        } finally {
          this.deciding = false;
        }
      },
      compare: (now: string, mine: string, at: number, onTyped: (mine: string) => void) =>
        compareTexts(this.editor, now, mine, { mine: at, missed: true }, onTyped),
      arrived: () => this.arrived(),
      comes: (kept: AskedDraft) => this.broughtIn.some(({ key }) => key === kept.key),
      put: (content: string) => this.putIn(content),
      copy: (content: string) => this.copyBeside(path, content, "copiedOnly"),
      copyTheirs: (content: string) => this.copyBeside(path, content, "keptTheirs"),
      failed: (error: unknown) => this.refused(error),
      onAsk: () => {
        if (this.told && !this.queue.inConflict) this.line.hide();
      },
    };
    this.missed = new KeptWords(path, this.drafts, page, this.deps.before, askFrom);
  }

  /** Words of pages that ended meanwhile. While this one is `opening`, the queue looks after those typed alone. */
  private async setEndedAside(opening = false): Promise<void> {
    const { path } = this;
    const living = await this.drafts.livingNow();
    if (path === this.path) this.drafts.setAside(path, living, { own: false, alone: !opening && this.live !== null });
  }

  /** The text of another page of this person that ended before it was saved. */
  private async offerNext(): Promise<void> {
    // A page nobody looks at would take the text away from the one that is looked at.
    const busy = () => !isVisible() || this.reading || this.locked || this.between !== null || this.composing || this.deciding;
    if (busy() || (this.hold.other && !this.live)) return;
    const { opening, live } = this;
    await this.setEndedAside();
    if (opening !== this.opening || busy()) return;
    if (live) {
      // Into the same room letter by letter: none of them comes twice.
      if (live === this.live && this.drafts.asked(this.path).length) this.bringIn(live, this.began);
    } else {
      const content = await this.queue.offerNext();
      if (content !== null) {
        this.show(content, true);
        this.line.showNotice(text("restored"));
        await this.queue.flush();
      }
    }
    if (opening !== this.opening) return;
    await this.askAboutKept(opening);
    await this.nameElsewhere();
  }

  /** One at a time, when the line has nothing else to say. */
  private async nameElsewhere(): Promise<void> {
    const { opening } = this;
    if (!this.line.element.hidden || (!this.queue.isOpen && !this.live)) return;
    const kept = await this.elsewhere.next(this.path);
    if (opening !== this.opening || this.queue.inConflict || !isVisible()) return;
    if (!kept) {
      const n = this.elsewhere.nobodys();
      if (n) this.line.showNotice(text("nobodys", { n: String(n) }));
      return;
    }
    this.line.showNotice(
      text(kept.gone ? "elsewhereGone" : "elsewhere", {
        name: this.nameFromHere(kept.path),
        day: keptUntil(),
      }),
      () => this.openElsewhere(kept),
      kept.gone ? "keepCopy" : "openCopy",
    );
    window.setTimeout(() => {
      const stood = opening === this.opening && !this.queue.inConflict && isVisible();
      if (stood) this.elsewhere.seen(kept);
    }, SEEN_AFTER_MS);
  }

  /** "methods.tex"; one of another document with its name: "supplementary/methods.tex". */
  private nameFromHere(path: string): string {
    const [there] = path.split("/");
    const { name } = nameOf(path);
    return there === this.path.split("/")[0] ? name : `${there.replace(/^\d+_/, "")}/${name}`;
  }

  /** Its file shows it. Where that cannot be opened, the text is saved beside it. */
  private async openElsewhere(kept: Elsewhere): Promise<void> {
    if (!kept.gone) await this.deps.onCopied(kept.path, true);
    if (this.path === kept.path || this.queue.inConflict) return;
    const copy = await this.queue.copyOf(kept.path, kept.text);
    this.elsewhere.done(kept);
    await this.deps.onCopied(copy, false);
    const name = this.nameFromHere(copy);
    // The list has the sections of this document only: the other one's cannot be opened from here.
    const open = name === nameOf(copy).name ? this.opens(copy) : undefined;
    this.line.showNotice(text("copiedOnly", { name }), open);
  }

  /** Until it is saved, the text is on this screen only. */
  private notKept(): void {
    if (!PERSON || this.saidNotKept) return;
    this.saidNotKept = true;
    this.line.showNotice(text("notKeptNow"));
  }

  private async copyBeside(path: string, content: string, says: "copiedOnly" | "keptTheirs"): Promise<void> {
    const copy = await this.queue.copyOf(path, content);
    if (!this.queue.inConflict) this.line.showNotice(text(says, nameOf(copy)), this.opens(copy));
    await this.deps.onCopied(copy, false);
  }

  /** Like something the person typed. It is saved, or kept in the browser, when this is done. */
  private async putIn(content: string): Promise<boolean> {
    const model = this.editor.getEditor().getModel();
    const now = this.editor.getValue();
    if (!model || this.locked || this.reading || !this.mayWrite) return false;
    if (this.hold.other && !this.queue.unsaved) return false;
    const change = oneChange(now, now.includes("\r\n") ? content.replace(/\r?\n/g, "\r\n") : content);
    if (change) insert(model, change);
    if (this.live) {
      await this.live.settled(SHARED_SAVE_MS);
      return this.keepShared();
    }
    await this.queue.flush();
    return this.queue.keepUnsaved();
  }

  /** The shared text, with what was typed here since `began`. */
  private bringAlong(live: LiveText, began: string, typed: string): boolean {
    const change = carried(began, live.content, typed);
    const own = oneChange(began, typed);
    const monaco = this.editor.getEditor();
    const place = monaco.getPosition();
    if (!change || !own) return false;
    const at = place ? (monaco.getModel()?.getOffsetAt(place) ?? 0) - own.from : 0;
    this.line.hide();
    this.showShared(live, change);
    const model = monaco.getModel();
    // Who types goes on where they were: behind the own letters.
    if (model && at >= 0 && at <= own.text.length) monaco.setPosition(model.getPositionAt(change.from + at));
    return true;
  }

  private showShared(live: LiveText, change?: Change): void {
    const monaco = this.editor.getEditor();
    const place = monaco.saveViewState();
    this.stopTimer();
    this.joining = null;
    this.live = live;
    this.queue.close();
    if (!live.unsaved) this.began = live.content;
    this.showing = true;
    try {
      live.bind(monaco);
      const model = monaco.getModel();
      if (change && model) insert(model, change);
    } finally {
      this.showing = false;
    }
    if (place) monaco.restoreViewState(place);
    this.keepShared();
    this.showHold();
    void this.showCopy(live);
  }

  /** Another program removed words: whoever may write learns where they are. */
  private async showCopy(live: LiveText): Promise<void> {
    const { path } = this;
    const name = live.copy;
    if (this.live !== live || !this.mayWrite || !name) return;
    if (this.kept.name !== name) {
      this.kept = { name, text: null };
      const text = await keptText(path, name);
      if (this.live !== live || this.path !== path || this.kept.name !== name) return;
      this.kept.text = text;
    }
    const again = () => this.sharedIs(live, this.liveState);
    if (this.kept.text !== null && hasAllOf(live.content, this.kept.text)) {
      if (!this.liveLine.tells) return;
      this.liveLine.textIsBack(path, name, again);
      again();
    } else if (this.liveLine.kept(path, name, again)) again();
  }

  private sharedIs(live: LiveText, state: LiveState): void {
    if (this.live !== live) return;
    this.liveState = state;
    if (state === "saved" && !live.unsaved) {
      this.drafts.drop(this.path);
      this.drafts.dropShared(this.path);
      for (const kept of this.broughtIn.splice(0)) this.drafts.dropAsked(kept);
      this.began = live.content;
    }
    this.liveLine.say(state);
    if (state === "saved" && this.liveLine.tells) this.deps.onState("");
    else if (state === "saved" || state === "saving") this.deps.onState(state);
    else if (state === "unsaved") this.deps.onState("error");
    else this.deps.onState(live.unsaved ? "changed" : "saved");
  }

  /** The text is shared no more: it is an ordinary file again, with all that is typed. */
  private async goOnAlone(live: LiveText, again: boolean): Promise<void> {
    if (this.live !== live) return;
    if (live.unsaved && !this.keepShared()) {
      // This browser keeps nothing: then the text stays where it can be copied.
      this.live = null;
      this.stranded = true;
      this.warned = false;
      this.lock(true);
      this.liveLine.say("ended");
      this.deps.onState("changed");
      return;
    }
    const leaving = this.locked;
    live.stop();
    this.live = null;
    // What is typed until the file is open is kept here. A browser that keeps nothing takes no key.
    const ended = this.editor.getValue();
    const kept = leaving || !this.mayWrite ? null : this.drafts.putBeside(this.path, ended, ended);
    this.between = kept && { ended, kept };
    this.lock(!kept);
    const fallback = { path: this.path, rejoin: again };
    this.fallback = fallback;
    if (leaving) return; // if the next file fails to open, the previous one can be retried
    await this.reopenAfterSharing(fallback);
  }

  private async reopenAfterSharing(fallback: SharedFallback, retry = true): Promise<void> {
    const opening = this.opening + 1;
    try {
      await this.open(fallback.path, fallback.rejoin, true);
    } catch (error) {
      // A navigation may have taken over while the read was in flight.
      if (opening !== this.opening || this.stranded) return;
      this.lock(true);
      this.deps.onState("error");
      if (this.refused(error) || (error instanceof HttpError && [401, 403].includes(error.status))) {
        fallback.denied = true;
        this.offerReopen(fallback, opening);
        return;
      }
      if (retry && transientRead(error) && this.canReopen(fallback, opening)) {
        await new Promise((resolve) => setTimeout(resolve, REOPEN_AFTER_MS));
        if (this.canReopen(fallback, opening)) await this.reopenAfterSharing(fallback, false);
        return;
      }
      this.offerReopen(fallback, opening);
    }
  }

  private canReopen(fallback: SharedFallback, opening: number): boolean {
    return this.fallback === fallback && opening === this.opening && !this.stranded &&
      !fallback.denied && this.hold.cutOff !== "signed out" && this.hold.cutOff !== "somebody else";
  }

  private offerReopen(fallback: SharedFallback, opening: number): void {
    if (this.fallback !== fallback || opening !== this.opening || this.stranded) return;
    if (!this.canReopen(fallback, opening)) {
      this.line.showNotice(text("sharingReopenDenied"), undefined, undefined, false);
      return;
    }
    this.line.showNotice(text("sharingReopenFailed"), () => {
      if (this.canReopen(fallback, opening)) void this.reopenAfterSharing(fallback, false);
    }, "retryOpen", false);
  }

  /** A key between the shared text and its file. */
  private keepBetween(between: BetweenDraft): void {
    const kept = this.drafts.changeAsked(between.kept, this.editor.getValue(), between.ended);
    if (kept) between.kept = kept;
    else {
      this.stranded = true;
      this.warned = false;
      this.lock(true);
      this.deps.onState("changed");
      this.line.showNotice(text("onlyHere"), undefined, undefined, false);
    }
  }

  /** The file, with what was typed since the shared text ended. Without a sure place it is asked about. */
  private showWithTyped(content: string, { ended, kept }: BetweenDraft): void {
    const typed = this.editor.getValue();
    const change = content.includes("\r") ? null : carried(ended, content, typed);
    this.show(change ? changed(content, change) : content, true);
    if (change) this.typed();
    // As anything typed alone from here on.
    if (typed === ended || (change && this.queue.keepUnsaved())) this.drafts.dropAsked(kept);
  }

  /**
   * Text of the shared one, kept in the browser until the server has said that
   * it is in the file: a dead line looks like an open one.
   */
  private keepShared(): boolean {
    const { live } = this;
    if (!live?.unsaved) return true;
    const { content, version } = live;
    const now = { text: content, version, sent: [], at: Date.now(), sure: true };
    if (live.neverSent) return this.drafts.keep(this.path, now); // as anything typed alone
    return this.drafts.keepShared(this.path, { ...now, ...live.state, began: this.began });
  }

  /** A page that is killed says no goodbye, and a dead line looks open. Counted from the first key. */
  private keepSharedSoon(): void {
    if (this.keeping) return;
    this.keeping = true;
    window.setTimeout(() => {
      this.keeping = false;
      if (!this.keepShared()) this.notKept();
    }, KEEP_AFTER_MS);
  }

  /** What was typed until now is saved, or known not to be. */
  async settled(): Promise<void> {
    this.stopTimer();
    await settleDraft(this.live, this.queue);
  }

  /** Settle the typing before asking the server to change this draft. */
  async prepareProposal(path: string): Promise<{ version?: string } | null> {
    const opening = this.opening;
    if (!this.canRefreshDraft(path)) return null;
    await this.settled();
    if (opening !== this.opening || !this.canRefreshDraft(path) ||
        this.composing || this.queue.unsaved || this.live?.unsaved) return null;
    const version = this.live ? this.live.version || undefined : this.queue.version;
    return { version: version === NO_FILE ? undefined : version };
  }

  async refreshProposalDraft(path: string): Promise<boolean> {
    if (!this.canRefreshDraft(path)) return false;
    if (this.live) {
      // Reopen through the shared-text recovery path, which keeps typing.
      const opening = this.opening + 1;
      await this.goOnAlone(this.live, true);
      return this.opening === opening && this.queue.isOpen && this.canRefreshDraft(path);
    }
    const opening = this.opening;
    return this.queue.refresh(() =>
      opening === this.opening && !this.live && this.canRefreshDraft(path));
  }

  private canRefreshDraft(path: string): boolean {
    return this.path === path && !this.reading && !this.locked && !this.fallback &&
      !this.stranded && !this.queue.inConflict;
  }

  /** Show `path` without a way to change it. It is not the open file. */
  async showOnly(path: string): Promise<boolean> {
    const opening = ++this.opening;
    this.lock(true);
    let theirs;
    try {
      theirs = await fileServer.read(path, true);
      if (!theirs) throw new Error("File not found");
    } catch (error) {
      if (opening === this.opening) this.notOpened(error);
      throw error;
    }
    if (opening !== this.opening) return false;
    this.put();
    this.reading = true;
    if (theirs.proposalBase) this.openedProposal = { path, base: theirs.proposalBase };
    this.queue.close();
    this.show(theirs.content, false);
    this.deps.onState("");
    this.stay();
    return true;
  }

  /** The file that was open is put away. */
  private put(): void {
    this.openedProposal = undefined;
    this.hold.leave();
    this.othersHad = false;
    this.inUse.hide();
    this.line.hide();
    this.joining?.stop();
    this.live?.stop();
    this.missed?.stop();
    this.missed = null;
    this.broughtIn = [];
    this.began = undefined;
    this.joining = this.live = null;
    this.stranded = this.begins = false;
    this.fallback = this.between = null;
    this.liveLine.hide();
  }

  /** The other file was refused: what is open can be written on, and the page says why. */
  notOpened(error?: unknown): void {
    if (this.fallback) {
      this.refused(error);
      this.offerReopen(this.fallback, this.opening);
      return;
    }
    const before = this.queue.isOpen || this.reading || this.live !== null;
    if (before) this.stay();
    if (before && !this.reading && !this.live) void this.join(this.opening);
    if (this.refused(error) || this.hold.cutOff) return;
    if (!this.queue.inConflict) this.line.showNotice(text(before ? "notOpened" : "nothingOpened"));
  }

  /** Nothing is open yet, and the page tries again by itself. */
  serverAway(away: boolean): void {
    if (away) this.line.showNotice(text("serverAway"));
    else this.line.hide();
  }

  /** Something was refused. True when that is because the sign-in has ended. */
  refused(error: unknown): boolean {
    this.hold.notHeard(error);
    return error instanceof HttpError && error.signedOut;
  }

  /** Ctrl+S. */
  saveNow(): void {
    this.stopTimer();
    if (this.live) return; // it is saved all the time
    if (this.queue.unsaved) void this.queue.flush();
    else void this.queue.look();
  }

  /** Letters are being put together: half a word is kept, and not sent. */
  private converts(now: boolean): void {
    this.composing = now;
    this.queue.converts(now);
    if (!now && this.queue.unsaved) this.typed();
  }

  private typed(): void {
    // Showing a file's own content is not an edit; saving it back rewrote the
    // file on every open.
    if (this.showing || this.reading || this.stranded) return;
    this.hold.typed();
    if (this.live) return this.keepSharedSoon();
    if (this.between) return this.keepBetween(this.between);
    this.queue.typed(this.editor.getValue());
    this.stopTimer();
    if (this.queue.inConflict) return;
    if (this.hold.other) {
      this.queue.keepUnsaved();
      return;
    }
    this.timer = window.setTimeout(() => {
      this.timer = null;
      void this.queue.flush();
    }, SAVE_DEBOUNCE_MS);
  }

  private look(): void {
    if (Date.now() - this.lookedAt < LOOK_AT_MOST_EVERY_MS) return;
    this.lookedAt = Date.now();
    void this.queue.look();
    void this.sign();
  }

  private sign(): Promise<void> {
    return this.hold.tick(document.visibilityState === "visible");
  }

  /** The server said whether somebody else is editing the file. */
  private heldBy(others: boolean): void {
    if (this.live) return;
    if (others) this.stopTimer();
    // They ended, or it was taken over: show what they wrote, save what waits.
    else if (this.othersHad) void this.queue.look();
    this.othersHad = others;
    this.showHold();
  }

  /**
   * The line, and whether the text can be changed. Who has unsaved text here
   * can go on in it: it is kept, and nothing that is typed gets lost.
   */
  private showHold(): void {
    const { other, lost, cutOff, heardAt } = this.hold;
    if (this.live) {
      // Who else is here is in the other line; that nothing can be saved is not.
      if (cutOff === "signed out" || cutOff === "somebody else") this.inUse.showCutOff(cutOff, heardAt);
      else this.inUse.hide();
      this.lock(this.locked);
      return;
    }
    // With a changed file the line below offers the copy, and more.
    const copy = this.queue.unsaved && !this.queue.inConflict;
    if (cutOff) this.inUse.showCutOff(cutOff, heardAt);
    else if (other) this.inUse.show(other, lost, copy);
    else this.inUse.hide();
    this.lock(this.locked);
  }

  private lock(locked: boolean): void {
    this.locked = locked;
    const others = this.live ? !this.mayWrite : this.hold.other !== null && !this.queue.unsaved;
    this.liveLine.onlyReads(this.live !== null && !this.mayWrite);
    const hasText = this.live !== null || this.between !== null || this.queue.isOpen;
    this.editor.setReadOnly(locked || this.stranded || this.reading || others || !hasText);
  }

  private leavePage(): void {
    this.keepShared();
    this.queue.keepUnsaved();
    this.stopTimer();
    void this.queue.flush();
  }

  /** While the person decides about the own text, the shared one does not take its place. */
  private async decide(action: () => Promise<void>): Promise<void> {
    if (this.live || this.deciding) return;
    this.deciding = true;
    try {
      await action();
    } finally {
      this.deciding = false;
    }
  }

  private async compare(): Promise<void> {
    const { opening } = this;
    const theirs = await this.queue.theirs();
    if (!theirs) return; // gone meanwhile, and the line says so
    const { compareTexts } = await import("./compare-texts");
    const { withMissing } = await import("./missing-words");
    if (opening !== this.opening || this.live) return;
    const { stored: began, compared } = this.queue;
    // My side has their words too: what goes away there, the person takes away.
    const both = withMissing(theirs.content, this.editor.getValue(), this.queue.stored).text;
    const { mine, choice } = await compareTexts(
      this.editor,
      theirs.content,
      both,
      { theirs: theirs.changedAt, mine: this.queue.typedAt },
      (typed) => this.queue.typedInComparison(typed, theirs.content),
    );
    if (opening !== this.opening || this.live) return;
    if (choice === "save" || mine !== both) {
      if (mine !== this.editor.getValue()) this.show(mine, true);
      this.queue.typedInComparison(mine, theirs.content);
    } else this.queue.typedInComparison(this.editor.getValue(), began, compared);
    if (choice === "save") {
      const { missing } = withMissing(mine, theirs.content);
      await this.saveOn(theirs, mine, missing);
    }
    else if (choice === "both") await this.keepCopy();
    else this.line.showAgain();
  }

  /** Save the own text; the line names the copy of theirs, and opens it. */
  private async saveOn(theirs: StoredFile, mine: string, keepTheirs: boolean): Promise<void> {
    await this.whileLocked(async () => {
      let path = "";
      await this.settle(async () => {
        path = await this.queue.saveOn(theirs, mine, keepTheirs);
      });
      if (!path) return;
      await this.deps.onCopied(path, false);
      const kept = text("keptTheirs", nameOf(path));
      // Changed once more just then: the question is there again, and names the copy too.
      if (this.queue.inConflict) this.line.addBefore(kept);
      else this.line.showNotice(kept, this.opens(path));
    });
  }

  /** What the button beside the name of a copy does. */
  private opens(path: string): () => Promise<void> {
    return () => this.deps.onCopied(path, true);
  }

  private async saveAgain(): Promise<void> {
    await this.settle(async () => {
      await this.queue.saveOn(null, this.editor.getValue());
    });
  }

  /** Save after a decision; the line goes, unless it is refused again. */
  private async settle(save: () => Promise<void>): Promise<void> {
    await save();
    if (this.queue.inConflict) return;
    this.line.hide();
    void this.join(this.opening);
  }

  private async keepCopy(): Promise<void> {
    await this.whileLocked(async () => {
      this.newerNotice = text("tookTheirs");
      const path = await this.queue.keepCopy();
      const gone = !this.queue.isOpen;
      const open = gone ? undefined : this.opens(path);
      this.line.showNotice(text(gone ? "copiedOnly" : "copied", nameOf(path)), open);
      await this.deps.onCopied(path, gone);
      if (!gone) void this.join(this.opening);
    });
  }

  private async takeTheirs(): Promise<void> {
    await this.whileLocked(async () => {
      this.newerNotice = text("tookTheirs");
      if (await this.queue.takeTheirs()) {
        void this.join(this.opening);
        return;
      }
      this.line.hide();
      await this.deps.onGone();
    });
  }

  /** Nothing can be typed while the own text is put away. */
  private async whileLocked(action: () => Promise<void>): Promise<void> {
    this.lock(true);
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
    const marked = place ? selected(monaco) : [];
    const change = place ? oneChange(this.editor.getValue(), content) : null;
    this.showing = true;
    try {
      this.editor.setValue(content);
    } finally {
      this.showing = false;
    }
    if (!place) return;
    monaco.restoreViewState(place);
    // The lines above can be others now: the cursor stays at its word.
    select(monaco, marked.map((ends) => ends.map((at) => movedBy(change, at))));
  }

  private stopTimer(): void {
    if (this.timer !== null) window.clearTimeout(this.timer);
    this.timer = null;
  }
}

const isVisible = (): boolean => document.visibilityState === "visible";

function transientRead(error: unknown): boolean {
  if (error instanceof HttpError)
    return [408, 500, 502, 503, 504].includes(error.status);
  return (
    error instanceof TypeError ||
    (error instanceof DOMException &&
      ["AbortError", "NetworkError", "TimeoutError"].includes(error.name))
  );
}

/** "5 January": the seven days begin when the line is seen. */
const keptUntil = (): string =>
  new Date(Date.now() + KEPT_FOR_MS).toLocaleDateString(document.documentElement.lang || "en", {
    month: "long",
    day: "numeric",
  });

type Monaco = ReturnType<MonacoEditor["getEditor"]>;

interface Selected {
  selectionStartLineNumber: number;
  selectionStartColumn: number;
  positionLineNumber: number;
  positionColumn: number;
}

/** Where each selection begins and where its cursor is, in letters from the top. */
function selected(monaco: Monaco): number[][] {
  const model = monaco.getModel();
  if (!model) return [];
  return (monaco.getSelections() ?? []).map((one: Selected) => [
    model.getOffsetAt({ lineNumber: one.selectionStartLineNumber, column: one.selectionStartColumn }),
    model.getOffsetAt({ lineNumber: one.positionLineNumber, column: one.positionColumn }),
  ]);
}

function select(monaco: Monaco, marked: number[][]): void {
  const model = monaco.getModel();
  if (!model || !marked.length) return;
  monaco.setSelections(
    marked.map((ends) => {
      const [start, cursor] = ends.map((at) => model.getPositionAt(at));
      return {
        selectionStartLineNumber: start.lineNumber,
        selectionStartColumn: start.column,
        positionLineNumber: cursor.lineNumber,
        positionColumn: cursor.column,
      };
    }),
  );
}

type Model = NonNullable<ReturnType<ReturnType<MonacoEditor["getEditor"]>["getModel"]>>;

function insert(model: Model, { from, to, text: typed }: Change): void {
  const [start, end] = [model.getPositionAt(from), model.getPositionAt(to)];
  const range = { startLineNumber: start.lineNumber, startColumn: start.column, endLineNumber: end.lineNumber, endColumn: end.column };
  model.pushEditOperations(null, [{ range, text: typed }], () => null);
}

/** Every line of `before` with something in it stands in `now`, wherever it is. */
function hasAllOf(now: string, before: string): boolean {
  return before.split("\n").every((line) => !line.trim() || now.includes(line.trim()));
}

function nameOf(path: string): { name: string } {
  return { name: path.split("/").pop() || path };
}
