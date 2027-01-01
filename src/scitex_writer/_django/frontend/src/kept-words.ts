/**
 * Words of the last visit that are not in the text: a question beside it.
 *
 * The text on the screen stays as it is, and so does saving it. The words lie in
 * the browser until they are in the file or the person has chosen.
 */

import { ChangedFileLine } from "./changed-file-line";
import { compareTexts } from "./compare-texts";
import type { AskedDraft, BrowserDrafts } from "./draft-store";
import { withMissing } from "./missing-words";

const LOOK_EVERY_MS = 800;
/** While the question stands, the server is asked only every so many looks. */
const SERVER_EVERY = 6;

/** The page the question stands on. */
export interface KeptWordsPage {
  /** The text on the screen. */
  now(): string;
  /** What the server has for sure; null when that is not known just now. */
  stored(): string | null;
  look(): Promise<void>;
  /** Nobody is putting letters together or choosing something else. */
  free(): boolean;
  decide(action: () => Promise<void>): Promise<void>;
  compare(
    now: string,
    mine: string,
    writtenAt: number,
    onTyped: (mine: string) => void,
  ): ReturnType<typeof compareTexts>;
  /** Kept words that are on their way into a shared text are on the screen. False: not yet. */
  arrived(): Promise<boolean>;
  /** These words are on their way into the shared text, deletions too. */
  comes(kept: AskedDraft): boolean;
  /** Like something typed, and kept from then on. False: it cannot be changed. */
  put(text: string): Promise<boolean>;
  copy(text: string): Promise<void>;
  /** The text of others, before some of it goes. */
  copyTheirs(text: string): Promise<void>;
  failed(error: unknown): boolean;
  /** The question is shown. */
  onAsk(): void;
}

export class KeptWords {
  private asked: AskedDraft | null = null;
  private over = false;
  /** What the last look found, per copy: the same texts are not compared again. */
  private readonly seen = new Map<
    string,
    { text: string; missing: boolean; shorter: boolean }[]
  >();
  private askedShorter = false;
  private readonly line = new ChangedFileLine({
    compare: () => this.choose((kept) => this.compare(kept)),
    keepCopy: () => this.choose((kept) => this.copy(kept)),
    takeTheirs: () =>
      this.choose(async (kept) => {
        if (!this.drafts.withdrawRecovery(kept)) throw withdrawalFailed();
        this.done(kept);
      }),
    saveAgain: async () => undefined,
    failed: (error) => this.page.failed(error),
  });

  constructor(
    private readonly path: string,
    private readonly drafts: BrowserDrafts,
    private readonly page: KeptWordsPage,
    before: HTMLElement,
    /** Until then the server may still save them. */
    public askFrom: number,
  ) {
    this.line.element.classList.add("kept-words-line");
    before.before(this.line.element);
    void this.watch();
  }

  /** Nothing is left to ask about, and nobody watches any more. */
  get ended(): boolean {
    return this.over;
  }

  stop(): void {
    this.over = true;
    this.line.element.remove();
  }

  private async watch(): Promise<void> {
    for (let looks = 1; !this.over; looks++) {
      if (this.page.free()) this.see();
      if (this.over) return;
      await new Promise((resolve) => setTimeout(resolve, LOOK_EVERY_MS));
      if (!this.over && (!this.asked || looks % SERVER_EVERY === 0))
        await this.page.look();
    }
  }

  private see(): void {
    const stored = this.page.stored();
    const all = this.drafts.asked(this.path);
    if (!all.length) return this.stop();
    const open = all.filter((kept) => {
      if (stored === null || this.differs(stored, kept)) return true;
      if (!this.drafts.withdrawRecovery(kept)) return true;
      this.drafts.dropAsked(kept);
      return false;
    });
    const now = this.page.now();
    const next =
      Date.now() < this.askFrom
        ? undefined
        : open.find((kept) => this.differs(now, kept));
    const shorter = next !== undefined && !this.look(now, next).missing;
    if (next?.key === this.asked?.key && shorter === this.askedShorter) return;
    [this.asked, this.askedShorter] = [next ?? null, shorter];
    if (!next) return this.line.hide();
    this.line.showConflict({
      gone: false,
      changedBy: {},
      kept: true,
      missed: true,
      shorter,
    });
    this.page.onAsk();
  }

  /** Something is to be said about `kept`. */
  private differs(now: string, kept: AskedDraft): boolean {
    const { missing, shorter } = this.look(now, kept);
    return missing || (shorter && !this.page.comes(kept));
  }

  private look(
    now: string,
    kept: AskedDraft,
  ): { missing: boolean; shorter: boolean } {
    const last = this.seen.get(kept.key) ?? [];
    let found = last.find((one) => one.text === now);
    if (!found) {
      const { missing, shorter } = withMissing(now, kept.text, kept.began);
      found = { text: now, missing, shorter };
      // Two texts for each copy: the one on the screen and the one on the server.
      this.seen.set(kept.key, [found, ...last].slice(0, 2));
    }
    return found;
  }

  private choose(action: (kept: AskedDraft) => Promise<void>): Promise<void> {
    return this.page.decide(async () => {
      if (this.asked) await action(this.asked);
      if (this.asked && !this.over) this.line.showAgain();
    });
  }

  private async compare(kept: AskedDraft): Promise<void> {
    const now = this.page.now();
    const merged = withMissing(now, kept.text, kept.began);
    if (!merged.missing) return; // they came just now: the next look takes the question away
    const shown = merged.text;
    const tellsMore =
      merged.unresolved || (kept.began === undefined && merged.shorter);
    let [own, room] = [kept, true];
    const { mine, choice } = await this.page.compare(
      now,
      shown,
      kept.at,
      (typed) => {
        // Once the comparison is edited it holds a new textual draft. Keep the
        // old update from arriving after that draft has taken its place.
        if (!this.drafts.withdrawRecovery(kept)) {
          room = false;
          return;
        }
        if (own.key === kept.key) own = this.drafts.beside(this.path, kept);
        const next = this.drafts.changeAsked(own, typed, now);
        room = next !== null;
        this.asked = own = next ?? own;
        this.seen.delete(own.key);
      },
    );
    const changed = mine !== shown;
    // Going back keeps what was typed here; without room in the browser, as a copy.
    if (choice === "both" || (choice === "back" && changed && !room)) {
      await this.copy({ ...own, text: changed ? mine : kept.text }, kept);
      if (own.key !== kept.key && !tellsMore) this.drafts.dropAsked(kept);
      return;
    }
    if (choice === "back" && own.key !== kept.key) {
      if (!changed) this.drafts.dropAsked(own);
      else if (
        !tellsMore &&
        !withMissing(this.page.now(), kept.text, kept.began).unresolved
      )
        this.drafts.dropAsked(kept);
      return;
    }
    if (this.over || choice === "back" || mine === now) return;
    if (!this.drafts.withdrawRecovery(kept)) {
      if (changed && !room) await this.page.copy(mine);
      throw withdrawalFailed();
    }
    // Somebody may have written meanwhile: what was chosen goes into the text of now.
    const arrived = await this.page.arrived();
    if (!arrived) throw new Error("The text cannot be changed now");
    // The kept words may stand there by themselves now: then they are not new any more.
    const chosen = () => {
      const text = this.page.now();
      const came = !withMissing(text, kept.text, kept.began).missing;
      return withMissing(text, mine, came ? shown : now);
    };
    const theirs = this.page.now();
    // Nothing says what the person began from: what goes may be the work of somebody else.
    if (kept.began === undefined && withMissing(chosen().text, theirs).missing)
      await this.page.copyTheirs(theirs);
    const selected = chosen();
    if (
      selected.text === this.page.now() &&
      withMissing(selected.text, kept.text, kept.began).missing
    )
      return;
    if (!(await this.page.put(selected.text)))
      throw new Error("The text cannot be changed now");
    const keepOriginal =
      tellsMore ||
      selected.unresolved ||
      withMissing(this.page.now(), kept.text, kept.began).unresolved;
    if (own.key !== kept.key && !keepOriginal) this.drafts.dropAsked(kept);
    this.done(own, own.key === kept.key && keepOriginal);
  }

  private async copy(kept: AskedDraft, recovering = kept): Promise<void> {
    const withdrawn = this.drafts.withdrawRecovery(recovering);
    await this.page.copy(kept.text);
    if (!withdrawn) throw withdrawalFailed();
    this.done(kept);
  }

  /** `goesOn`: what it lacks is still to be told. */
  private done(kept: AskedDraft, goesOn = false): void {
    if (!goesOn) this.drafts.dropAsked(kept);
    this.asked = null;
    this.line.hide();
  }
}

function withdrawalFailed(): Error {
  return new Error(
    "The recovered draft could not be withdrawn from shared browser storage",
  );
}
