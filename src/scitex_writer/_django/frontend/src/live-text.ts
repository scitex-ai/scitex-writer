/**
 * One text that several people and their agents write at the same time.
 *
 * The page has a copy of the shared text (Yjs) and tells the server each change;
 * the server merges, saves the file, and says how far each page's letters are in
 * it. A line that breaks is taken up again, and what was typed meanwhile is sent.
 */

import { MonacoBinding } from "y-monaco";
import * as sync from "y-protocols/sync";
import * as decoding from "lib0/decoding";
import * as encoding from "lib0/encoding";
import * as Y from "yjs";

import { keptLetters, placeableLetters, writersOf } from "./kept-letters";
import {
  recoverySource,
  watchRecoveryChoices,
  type KeptUpdate,
} from "./kept-recovery";
import { LivePresence, type Writer } from "./live-shared/presence";
import {
  CURSORS,
  FramePieces,
  hex,
  MESSAGE_BYTES,
  RIGHTS,
  ROOM,
  SAVED,
  SYNC,
  unhex,
  utf8,
  type Said,
} from "./live-shared/wire";
export type { Writer } from "./live-shared/presence";

/** Closed for good: nothing changes by trying again. */
const NOT_AGAIN = [4400, 4403, 4413, 4429];
const FIRST_WAIT_MS = 500;
const LONGEST_WAIT_MS = 3000;
/** Of a page that is not in the text yet: it saves alone meanwhile. */
const LONGEST_WAIT_OUTSIDE_MS = 15000;
/** So often a line may fail that was never open: then this server has no shared texts. */
const TRIES = 8;
/** A phone cuts the lines of a page nobody looks at, and does not always say so. */
const LONG_AWAY_MS = 20000;
/** The server tells of each save. So long without a word while something waits: the line is dead. */
const SILENT_MS = 15000;
/** Somebody holds the delete key down: the server counts the messages of a page. */
const ASK_EVERY_MS = 500;

/** `unsaved`: the server cannot save. `away`: no line. `ended`: the text is only here. */
export type LiveState = "saved" | "saving" | "unsaved" | "away" | "ended";

export interface LiveTextEvents {
  onState(state: LiveState): void;
  onWriters(writers: Map<number, Writer>, own: number): void;
  onRight(mayWrite: boolean): void;
  /** `copy` has another name now, perhaps. */
  onCopy(): void;
  /** This text is shared no more; `again` when a new one may be. The editor's text stays. */
  onEnd(again: boolean): void;
}

type Editor = ConstructorParameters<typeof MonacoBinding>[2] extends
  Set<infer E> | undefined
  ? E
  : never;

export class LiveText {
  /** The version of the file the server had last. */
  version = "";
  /** The newest text that was put aside before another program removed words. */
  copy = "";
  /** Every version it named: whether a save of our own reached the shared text. */
  readonly versions = new Set<string>();
  readonly ready: Promise<boolean>;

  private readonly doc = new Y.Doc();
  private readonly text = this.doc.getText("text");
  private readonly people: LivePresence;
  private socket: WebSocket | null = null;
  private room = "";
  private wait = FIRST_WAIT_MS;
  private again = 0;
  private synced = false;
  /** On this line the text has not come yet: what the server says of the file waits for it. */
  private early: Said | null = null;
  private textCame = false;
  /** A line was open once: this server has shared texts. */
  private reached = false;
  private tries = 0;
  private hiddenAt = 0;
  private heardAt = Date.now();
  private listening = 0;
  private over = false;
  private mayWrite = false;
  private couldSave = true;
  private changedAt = 0;
  /** Since the last change the server has not yet said that all is in the file. */
  private open = false;
  /** A deletion has no number in what the server says: true until the server spoke after it. */
  private unheard = false;
  /** For that it is asked: the answer is what it says of the file behind a question of its own. */
  private asked: "not yet" | "no" | "yes" | "answering" = "not yet";
  private readonly frames = new FramePieces();
  /** Something was deleted since it was asked. */
  private askAgain = false;
  private askedAt = 0;
  private askLater = 0;
  /** Before the last change everything was in the file. */
  private allElseSaved = false;
  /** The last change was too big for the line, and all else is in the file: no word of it is with the server. */
  neverSent = false;
  /** Pages of earlier visits whose letters this one brought: they count as its own. */
  private readonly brought = new Set<number>();
  /** Kept letters without a place here so far: they are not in the text, and the person is asked. */
  private readonly waiting = new Map<string, () => boolean>();
  private readonly stopWatchingRecovery: () => void;
  private inFile = new Map<number, number>();
  private undone: Y.UndoManager | null = null;
  private unbind: (() => void) | null = null;
  private isReady!: (yes: boolean) => void;

  constructor(
    private readonly address: string,
    private readonly events: LiveTextEvents,
  ) {
    this.ready = new Promise((resolve) => (this.isReady = resolve));
    this.stopWatchingRecovery = watchRecoveryChoices((kept) =>
      this.cancelTakeUp(kept),
    );
    this.people = new LivePresence(
      this.doc,
      (said) => this.send(CURSORS, (e) => encoding.writeVarUint8Array(e, said)),
      (writers, own) => {
        if (!this.over) this.events.onWriters(writers, own);
      },
    );
    this.doc.on(
      "beforeTransaction",
      () => (this.allElseSaved = !this.unsaved && !this.open),
    );
    this.doc.on(
      "update",
      (
        update: Uint8Array,
        origin: unknown,
        _doc: Y.Doc,
        { deleteSet }: Y.Transaction,
      ) => {
        if (origin === this) {
          this.foundPlace();
          return this.people.show();
        }
        this.changedAt = Date.now();
        this.open = true;
        this.send(SYNC, (e) => sync.writeUpdate(e, update));
        if (deleteSet.clients.size) this.ask();
        this.report();
      },
    );
    window.addEventListener("online", this.backOnline);
    document.addEventListener("visibilitychange", this.seenAgain);
    this.listening = window.setInterval(() => this.listen(), 1000);
    this.connect();
  }

  /** Letters of this page that are not known to be in the file. */
  get unsaved(): boolean {
    if (!this.changedAt) return false;
    if (!this.couldSave) return true;
    const missing = [this.doc.clientID, ...this.brought].some(
      (page) => (this.inFile.get(page) ?? 0) < Y.getState(this.doc.store, page),
    );
    return this.open || missing || this.unheard;
  }

  /** The shared text as this page has it. */
  get content(): string {
    return this.text.toString();
  }

  /** Of this text for the browser to keep: the letters that are not in the file, with their numbers. */
  get state(): { room: string; state: string } {
    return { room: this.room, state: keptLetters(this.doc, this.inFile) };
  }

  /** The line was closed for good. */
  get ended(): boolean {
    return this.over;
  }

  /**
   * Letters of an earlier visit. Those the text has already stay as they are.
   * False in another room: there each of them would count as a new one. False also
   * when some have no place here: the person is asked about those.
   */
  takeUp(kept: KeptUpdate): boolean {
    if (this.over || !this.room || kept.room !== this.room) return false;
    const stored = recoverySource(kept);
    if (!stored) return false;
    try {
      return this.placeKept(kept.state, stored);
    } catch (error) {
      console.error("[writer] a kept text could not be read", error);
      return false;
    }
  }

  /** A choice withdraws the part of this draft that has not entered the room. */
  cancelTakeUp(kept: KeptUpdate): void {
    if (kept.room === this.room) this.waiting.delete(kept.state);
  }

  private placeKept(kept: string, stillStored: () => boolean): boolean {
    const placed = stillStored() ? placeableLetters(this.doc, kept) : null;
    if (!placed || !stillStored()) {
      this.waiting.delete(kept);
      return false;
    }
    const { update, complete } = placed;
    if (complete) this.waiting.delete(kept);
    else this.waiting.set(kept, stillStored);
    if (update) {
      for (const page of writersOf(kept)) this.brought.add(page);
      Y.applyUpdate(this.doc, update); // Send and acknowledge it like a local edit.
    }
    return complete;
  }

  /** New text may give unresolved drafts a place. */
  private foundPlace(): void {
    for (const [kept, stored] of this.waiting) this.placeKept(kept, stored);
  }

  /** They may not even have arrived. */
  get atRisk(): boolean {
    // A line that is just back has not handed over what was typed without it.
    const open =
      this.textCame &&
      this.socket?.readyState === WebSocket.OPEN &&
      !this.socket.bufferedAmount;
    return this.unsaved && !(open && this.couldSave);
  }

  /** The editor shows the shared text from now on, and each change goes there. */
  bind(editor: Editor): void {
    const model = editor.getModel();
    if (!model || this.unbind) return;
    model.setEOL(0); // one letter for the end of a line, as in the shared text
    const binding = new MonacoBinding(
      this.text,
      model,
      new Set([editor]),
      this.people.awareness,
    );
    // Undo takes back the own letters only, wherever they stand by now.
    this.undone = new Y.UndoManager(this.text, {
      trackedOrigins: new Set([binding]),
    });
    const keys = editor.onKeyDown((event) => this.undo(event));
    this.unbind = () => {
      keys.dispose();
      this.undone?.destroy();
      binding.destroy();
    };
    // It draws a cursor when that moves; those who were here before are drawn now.
    (
      binding as unknown as { _rerenderDecorations(): void }
    )._rerenderDecorations();
    this.people.show();
    this.report();
  }

  /** Until all of this page is in the file, or `most` milliseconds. */
  async settled(most: number): Promise<void> {
    const until = Date.now() + most;
    while (this.unsaved && !this.over && Date.now() < until) {
      await new Promise((resolve) => setTimeout(resolve, 50));
    }
  }

  stop(): void {
    if (this.over) return;
    this.over = true;
    this.stopWatchingRecovery();
    window.removeEventListener("online", this.backOnline);
    document.removeEventListener("visibilitychange", this.seenAgain);
    window.clearInterval(this.listening);
    window.clearTimeout(this.again);
    window.clearTimeout(this.askLater);
    this.unbind?.();
    this.people.awareness.destroy(); // says goodbye while the line is still open
    this.socket?.close();
    this.isReady(false);
    this.doc.destroy();
  }

  /** The line keeps the order: what the server answers now it says with the deletion in its text. */
  private ask(): void {
    this.unheard = true;
    if (this.asked === "not yet" || this.socket?.readyState !== WebSocket.OPEN)
      return; // it is on the next line
    if (this.asked !== "no") this.askAgain = true;
    window.clearTimeout(this.askLater);
    if (this.asked !== "no") return;
    const wait = this.askedAt + ASK_EVERY_MS - Date.now();
    if (wait > 0) {
      this.askLater = window.setTimeout(
        () => this.ask(),
        Math.min(wait, ASK_EVERY_MS),
      );
      return;
    }
    [this.asked, this.askAgain, this.askedAt] = ["yes", false, Date.now()];
    this.socket.send(unhex(this.room));
  }

  private undo(event: {
    ctrlKey: boolean;
    metaKey: boolean;
    shiftKey: boolean;
    altKey: boolean;
    browserEvent: KeyboardEvent;
    preventDefault(): void;
    stopPropagation(): void;
  }): void {
    if (!(event.ctrlKey || event.metaKey) || event.altKey) return;
    const key = event.browserEvent.key.toLowerCase();
    const back = key === "z" && !event.shiftKey;
    if (!back && key !== "y" && key !== "z") return;
    event.preventDefault();
    event.stopPropagation();
    if (!this.mayWrite) return;
    if (back) this.undone?.undo();
    else this.undone?.redo();
  }

  // ------------------------------------------------------------------ the line

  /** The old line may look open for minutes after the network was gone. */
  private readonly backOnline = (): void => {
    const old = this.socket;
    window.clearTimeout(this.again);
    this.connect();
    old?.close();
  };

  /** A page in the background may have waited long: whoever looks at it waits no more. */
  private readonly seenAgain = (): void => {
    if (document.visibilityState !== "visible") {
      this.hiddenAt = Date.now();
      return;
    }
    const long = Date.now() - this.hiddenAt >= LONG_AWAY_MS;
    if (long || this.socket?.readyState === WebSocket.CLOSED) this.backOnline();
  };

  /** A phone that changes its network has a line that looks open for minutes. */
  private listen(): void {
    // The very first line may be such a one too: then the text never came.
    if (
      this.socket?.readyState !== WebSocket.OPEN ||
      (this.synced && !this.unsaved)
    )
      return;
    if (Date.now() - Math.max(this.heardAt, this.changedAt) >= SILENT_MS)
      this.backOnline();
  }

  private connect(): void {
    this.heardAt = Date.now();
    const socket = new WebSocket(this.address);
    this.socket = socket;
    socket.binaryType = "arraybuffer";
    [this.early, this.textCame, this.asked] = [null, false, "not yet"];
    this.frames.reset();
    socket.onopen = () => (this.reached = true);
    socket.onmessage = ({ data }) => {
      if (this.socket === socket && !this.over)
        this.hear(new Uint8Array(data as ArrayBuffer));
    };
    socket.onclose = ({ code }) => {
      if (this.over || this.socket !== socket) return;
      if (!this.reached && ++this.tries >= TRIES) return this.end();
      if (NOT_AGAIN.includes(code)) return this.end();
      this.people.forgetOthers();
      this.report();
      this.again = window.setTimeout(
        () => this.connect(),
        this.wait * (1 + Math.random()),
      );
      this.wait = Math.min(
        this.wait * 2,
        this.synced ? LONGEST_WAIT_MS : LONGEST_WAIT_OUTSIDE_MS,
      );
    };
  }

  private end(again = false): void {
    if (this.over) return;
    const bound = this.unbind !== null;
    this.stop();
    if (bound) this.events.onEnd(again);
  }

  private hear(bytes: Uint8Array): void {
    this.heardAt = Date.now();
    const message = this.frames.accept(bytes);
    if (!message) return;
    const rest = message.slice(1);
    if (message[0] === RIGHTS) return this.right(JSON.parse(utf8(rest)));
    if (message[0] === SAVED) return this.saved(JSON.parse(utf8(rest)));
    if (message[0] === ROOM) return this.enter(message);
    const said = decoding.createDecoder(rest);
    if (message[0] === CURSORS)
      return this.people.receive(decoding.readVarUint8Array(said));
    if (rest[0] === sync.messageYjsSyncStep1 && this.asked === "yes") {
      // The answer to our own question. All of this page went out on this line already;
      // sent again, it would be every deletion the paper ever had.
      this.asked = "answering";
      return;
    }
    const answer = encoding.createEncoder();
    encoding.writeVarUint(answer, SYNC);
    const kind = sync.readSyncMessage(said, answer, this.doc, this);
    if (encoding.length(answer) > 1) this.put(encoding.toUint8Array(answer));
    if (kind === sync.messageYjsSyncStep1 && this.asked === "not yet") {
      this.asked = "no";
      if (this.unheard) this.ask(); // it went out just now
    }
    if (kind !== sync.messageYjsSyncStep2) return;
    this.synced = this.textCame = true;
    if (this.early) this.saved(this.early);
    this.wait = FIRST_WAIT_MS;
    this.isReady(true);
    this.report();
  }

  private enter(message: Uint8Array): void {
    const room = hex(message);
    // In another room each letter of this page would count as a new one.
    if (this.room && this.room !== room) return this.end(true);
    this.room = room;
    this.socket?.send(message);
    this.send(SYNC, (e) => sync.writeSyncStep1(e, this.doc));
    this.people.announce();
  }

  private right(said: { write: boolean }): void {
    const lost = this.mayWrite && !said.write;
    this.mayWrite = said.write;
    if (lost) this.waiting.clear();
    // What was typed last may have been refused: the page goes on by itself.
    if (lost && this.unsaved) return this.end();
    this.events.onRight(said.write);
  }

  private saved(said: Said): void {
    if (!this.textCame) {
      // A version is named only once its words are here: it says what this text began from.
      this.early = said;
      return;
    }
    if (this.asked === "answering") {
      [this.asked, this.unheard] = ["no", this.askAgain];
      if (this.askAgain) this.ask();
    }
    this.open = said.open;
    this.copy = said.copy;
    this.events.onCopy();
    this.couldSave = said.saved;
    this.version = said.version;
    this.versions.add(said.version);
    this.inFile = Y.decodeStateVector(unhex(said.has));
    this.report();
  }

  private send(kind: number, fill: (encoder: encoding.Encoder) => void): void {
    if (this.socket?.readyState !== WebSocket.OPEN || !this.room) return;
    const message = encoding.createEncoder();
    encoding.writeVarUint(message, kind);
    fill(message);
    this.put(encoding.toUint8Array(message));
  }

  /** More than the server takes would cut the line again and again: the page saves alone. */
  private put(message: Uint8Array): void {
    if (message.length <= MESSAGE_BYTES) return this.socket?.send(message);
    this.neverSent = this.allElseSaved;
    window.setTimeout(() => this.end());
  }

  // -------------------------------------------------------------- what is shown

  private report(): void {
    if (this.over || !this.unbind) return;
    if (this.socket?.readyState !== WebSocket.OPEN)
      return this.events.onState("away");
    if (!this.couldSave) return this.events.onState("unsaved");
    if (!this.unsaved && !this.open) return this.events.onState("saved");
    this.events.onState("saving");
  }
}
