/**
 * "Somebody is editing this": keeps the own hold on the open file, and knows
 * who else has it. The server decides; this only sends the signs.
 *
 * The own hold begins with the first typed character, never by opening. It
 * ends when the file is left or nothing was typed for ten minutes; without a
 * further sign the server ends it by itself.
 *
 * No DOM, no network and no clock of its own: all are handed in.
 */

export interface Hold {
  mine: boolean;
  /** The same account, in another window. */
  yourself: boolean;
  kind: "person" | "ai";
  /** Empty when it is not known. */
  name: string;
  /** Unix times in seconds. */
  since: number;
  until: number;
}

export type Sign = "go on" | "look" | "take over" | "end";

export interface HoldServer {
  /** Null when this server or this file knows no holds. */
  sign(path: string, sign: Sign): Promise<{ hold: Hold | null; version?: string; build?: string } | null>;
}

export interface HoldEvents {
  /** Somebody else has the file, or nobody (null). */
  onOther(other: Hold | null): void;
  /** The version the server holds now. */
  onVersion(version: string): void;
  /** The build of the page the server has now. */
  onBuild?(build: string): void;
  /** The signs do not arrive, or they do again (null). */
  onCutOff(why: CutOff | null): void;
}

/** What is known of the other one is too old to be told, or the page is signed out. */
export type CutOff = "no answer" | "signed out" | "somebody else";

export const IDLE_MS = 10 * 60 * 1000;
/** Without a sign the server ends a hold after this time (SECONDS in _in_use.py). */
const HOLD_LASTS_MS = 90 * 1000;

export class HoldKeeper {
  private path: string | null = null;
  private mine = false;
  private typedAt = 0;
  private asked = 0;
  private starting = false;
  private wasMine = false;
  private holder: Hold | null = null;
  private heard = 0;
  private cut: CutOff | null = null;

  constructor(
    private readonly server: HoldServer,
    private readonly events: HoldEvents,
    private readonly now: () => number = Date.now,
  ) {}

  /** The other one took it from this page. */
  get lost(): boolean {
    return this.wasMine;
  }

  /** Who else has the open file. */
  get other(): Hold | null {
    return this.holder;
  }

  /** Why nothing is known now. */
  get cutOff(): CutOff | null {
    return this.cut;
  }

  /** When the server answered last. */
  get heardAt(): number {
    return this.heard;
  }

  open(path: string): Promise<void> {
    this.reset(path);
    return this.ask("look");
  }

  /** Another file is opened, or none. */
  leave(): void {
    this.end();
    this.reset(null);
  }

  /** The page is left, or nobody types here any more. */
  end(): void {
    if (this.path === null || !this.mine) return;
    this.mine = false;
    this.asked++; // an answer that is on its way is outdated
    void this.server.sign(this.path, "end").catch(() => undefined);
  }

  typed(): void {
    this.typedAt = this.now();
    if (this.mine || this.holder || this.starting) return;
    this.starting = true;
    void this.ask("go on").finally(() => {
      this.starting = false;
    });
  }

  /** Every few seconds. A page nobody looks at asks for nothing. */
  tick(visible: boolean): Promise<void> {
    if (this.mine && this.now() - this.typedAt >= IDLE_MS) this.end();
    if (this.mine) return this.ask("go on");
    return visible ? this.ask("look") : Promise.resolve();
  }

  /** The person decided to. */
  takeOver(): Promise<void> {
    this.typedAt = this.now();
    return this.ask("take over", true);
  }

  /** A save was refused because of `hold`. */
  refused(hold: Hold): void {
    this.asked++;
    this.know(hold);
  }

  private reset(path: string | null): void {
    this.path = path;
    this.mine = this.wasMine = this.starting = false;
    this.holder = null;
    this.asked++;
    this.hear();
  }

  /** The server answered. */
  hear(): void {
    this.heard = this.now();
    this.setCutOff(null);
  }

  /** The server refused, or did not answer. */
  notHeard(error: unknown): void {
    const refusal = error as { signedOut?: boolean; body?: { code?: unknown } } | null;
    if (refusal?.body?.code === "somebody_else") this.setCutOff("somebody else");
    else if (refusal?.signedOut) this.setCutOff("signed out");
    else if (this.holder && this.now() - this.heard >= HOLD_LASTS_MS) this.setCutOff("no answer");
  }

  private setCutOff(why: CutOff | null): void {
    if (why === this.cut) return;
    this.cut = why;
    this.events.onCutOff(why);
  }

  private async ask(sign: Sign, aloud = false): Promise<void> {
    const { path } = this;
    if (path === null) return;
    const number = ++this.asked;
    let answer;
    try {
      answer = await this.server.sign(path, sign);
    } catch (error) {
      if (number === this.asked) this.notHeard(error);
      if (aloud) throw error;
      return; // the next sign tries again
    }
    // Only the newest question counts, and only for the open file.
    if (number !== this.asked) return;
    if (!answer) {
      this.reset(null);
      this.events.onOther(null);
      return;
    }
    this.know(answer.hold);
    if (answer.build) this.events.onBuild?.(answer.build);
    if (answer.version !== undefined) this.events.onVersion(answer.version);
  }

  private know(hold: Hold | null): void {
    this.hear();
    const mine = hold !== null && hold.mine;
    this.holder = mine ? null : hold;
    this.wasMine = this.holder !== null && (this.wasMine || this.mine);
    this.mine = mine;
    this.events.onOther(this.holder);
  }
}
