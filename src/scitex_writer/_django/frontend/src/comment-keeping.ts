/**
 * Keeps the comments beside the PDF with the paper.
 *
 * Each comment has its own small queue: made, changed, deleted, one request at
 * a time. What did not reach the server stays here and is sent again, so no
 * word is lost while the page is open, and `unsaved` says that there is some.
 */

import type { Annotation, Answer } from "./annotations";

/** What the server says about one comment. */
export interface KeptComment extends Omit<Annotation, "source" | "ts"> {
  /** The PDF it was drawn on: "manuscript", "manuscript.ja". */
  paper: string;
  name: string;
  me: boolean;
  agent: boolean;
  at: number;
}

/** All comments, and which PDF of each kind the paper has now. */
export interface KeptComments {
  comments: KeptComment[];
  pdfs: Record<string, string>;
}

export interface CommentsAddress {
  all(): Promise<KeptComments>;
  add(body: object): Promise<KeptComment>;
  edit(body: object): Promise<KeptComment>;
  remove(id: string): Promise<unknown>;
}

/** `failed` is tried again by itself, `refused` is not: the server has said no. */
export type KeepingState = "saved" | "saving" | "failed" | "refused";

type Change = Partial<Pick<Annotation, "text" | "category" | "status">>;

/** A comment this page has drawn or changed. */
interface Own {
  /** As it was drawn, until the server has it. */
  draft: Annotation | null;
  /** The number the server gave. */
  id: string;
  paper: string;
  change: Change;
  /** Given here, and not known to be with the paper yet. */
  answers: Answer[];
  removed: boolean;
  busy: boolean;
  trouble?: "failed" | "refused";
  timer?: ReturnType<typeof setTimeout>;
}

const AFTER_THE_LAST_LETTER_MS = 800;
const AGAIN_MS = 5000;
const READ_AT_MOST = 3;

/** An answer that stays the same however often one asks. */
function isRefusal(error: unknown): boolean {
  const status = (error as { status?: number }).status ?? 0;
  return status >= 400 && status < 500 && ![401, 408, 429].includes(status);
}

export class CommentKeeping {
  /** By the number this page knows a comment by. */
  private readonly own = new Map<string, Own>();
  private readonly gone = new Set<string>();
  /** As it was shown last: an answer may come when somebody has deleted its comment. */
  private readonly last = new Map<string, Annotation>();
  /** Counts what happens here, to know an answer that is older than that. */
  private steps = 0;
  /** The PDF on the screen; its name comes with the next answer. */
  private pdf = { build: "" };

  constructor(
    private readonly address: CommentsAddress,
    private readonly onState: (state: KeepingState) => void = () => {},
  ) {}

  get unsaved(): boolean {
    return [...this.own.values()].some((one) => one.busy || this.toSend(one));
  }

  /** Resolve the local ID without changing the key of the open comment box. */
  keptThread(id: string): string | undefined {
    const local = this.own.get(id);
    if (local) return !local.removed && local.id ? local.id : undefined;
    return id.startsWith("ann:") ? undefined : id;
  }

  /** Another PDF has been put on the screen. */
  shows(): void {
    this.pdf = { build: "" };
  }

  /**
   * The comments of one PDF, and those drawn `here` that are still on their way.
   * Nothing when somebody writes all the time: what is shown is newer then.
   */
  async read(
    paper: string,
    here: () => Annotation[],
  ): Promise<Annotation[] | null> {
    for (let turn = 0; turn < READ_AT_MOST; turn++) {
      const { steps, pdf } = this;
      const { comments, pdfs } = await this.address.all();
      pdf.build ||= pdfs[paper] ?? "";
      if (steps === this.steps) return this.together(paper, comments, here());
    }
    return null;
  }

  private together(
    paper: string,
    answer: KeptComment[],
    here: Annotation[],
  ): Annotation[] {
    const kept = answer.filter(
      (one) => one.paper === paper && !this.gone.has(one.id),
    );
    const missing = here.filter(({ id }) => {
      const own = this.own.get(id);
      return own?.draft && !own.removed && own.paper === paper;
    });
    return [...kept.map((one) => this.shown(one)), ...missing, ...this.unanswered(paper, kept)];
  }

  /** Comments deleted by others, with an answer from here that nobody has: its words stay. */
  private unanswered(paper: string, kept: KeptComment[]): Annotation[] {
    const there = new Set(kept.map(({ id }) => id));
    return [...this.own].flatMap(([id, own]) => {
      const last = this.last.get(id);
      if (!last || last.paper !== paper || own.removed || there.has(own.id)) return [];
      return own.answers.length > 0 ? [{ ...last, answers: [...own.answers] }] : [];
    });
  }

  add(paper: string, drawn: Annotation): void {
    this.own.set(drawn.id, {
      draft: { ...drawn, build: this.pdf.build },
      id: "",
      paper,
      change: {},
      answers: [],
      removed: false,
      busy: false,
    });
    void this.send(drawn.id);
  }

  change(id: string, change: Change): void {
    Object.assign(this.of(id).change, change);
    this.later(id, AFTER_THE_LAST_LETTER_MS);
    this.say();
  }

  /** What was said stays said: an answer goes at once, and is not changed later. */
  answer(id: string, text: string): Answer {
    const mark = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
    const said = { text, name: "", agent: false, mark };
    this.of(id).answers.push(said);
    void this.send(id);
    return said;
  }

  remove(id: string): void {
    const own = this.of(id);
    own.removed = true;
    if (own.id) this.gone.add(own.id);
    void this.send(id);
  }

  private of(id: string): Own {
    let own = this.own.get(id);
    if (!own) {
      own = {
        draft: null,
        id,
        paper: "",
        change: {},
        answers: [],
        removed: false,
        busy: false,
      };
      this.own.set(id, own);
    }
    return own;
  }

  /** The page keeps the number it gave itself, so that an open box stays open. */
  private shown(kept: KeptComment): Annotation {
    const mine = [...this.own].find(([, own]) => own.id === kept.id);
    const { at, ...rest } = kept;
    const there = new Set(kept.answers?.map(({ mark }) => mark));
    const onTheWay = (mine?.[1].answers ?? []).filter(({ mark }) => !there.has(mark));
    const shown: Annotation = {
      ...rest,
      ...mine?.[1].change,
      answers: [...(kept.answers ?? []), ...onTheWay],
      id: mine?.[0] ?? kept.id,
      earlier: Boolean(kept.build && this.pdf.build && kept.build !== this.pdf.build),
      source: "writer",
      ts: new Date(at * 1000).toISOString(),
    };
    this.last.set(shown.id, shown);
    return shown;
  }

  private toSend(own: Own): boolean {
    return (
      own.draft !== null ||
      own.removed ||
      own.answers.length > 0 ||
      Object.keys(own.change).length > 0
    );
  }

  private later(id: string, ms: number): void {
    const own = this.of(id);
    clearTimeout(own.timer);
    own.timer = setTimeout(() => void this.send(id), ms);
  }

  private async send(id: string): Promise<void> {
    const own = this.of(id);
    if (own.busy) return; // the running one goes on with what came meanwhile
    clearTimeout(own.timer);
    own.busy = true;
    this.say();
    while (this.toSend(own)) {
      const change = own.change;
      try {
        if (own.removed) {
          await this.removeThere(own.id);
          this.own.delete(id);
          break;
        }
        own.change = {};
        if (own.draft) {
          own.id = (
            await this.address.add({
              ...own.draft,
              ...change,
              paper: own.paper,
            })
          ).id;
          own.draft = null;
          if (own.removed) this.gone.add(own.id);
        } else if (Object.keys(change).length > 0) {
          await this.address.edit({ id: own.id, ...change });
        } else {
          const [{ text, mark }] = own.answers;
          await this.address.edit({ id: own.id, answer: text, mark });
          own.answers.shift();
        }
        own.trouble = undefined;
        this.steps += 1;
      } catch (error) {
        console.warn("[writer] a comment was not saved", error);
        own.change = { ...change, ...own.change };
        own.busy = false;
        own.trouble = isRefusal(error) ? "refused" : "failed";
        if (own.trouble === "failed") this.later(id, AGAIN_MS);
        this.say();
        return;
      }
    }
    own.busy = false;
    this.say();
  }

  private async removeThere(id: string): Promise<void> {
    if (!id) return; // the server never had it
    try {
      await this.address.remove(id);
    } catch (error) {
      if ((error as { status?: number }).status !== 404) throw error; // gone already, as asked
    }
  }

  private say(): void {
    this.steps += 1;
    const troubles = [...this.own.values()].map((one) => one.trouble);
    if (troubles.includes("refused")) this.onState("refused");
    else if (troubles.includes("failed")) this.onState("failed");
    else this.onState(this.unsaved ? "saving" : "saved");
  }
}
