/**
 * What changed in the open section since this person last read it.
 *
 * A line above the text says how much others changed; the History pane shows it:
 * new words underlined, removed words struck out, who and when. The pane opens
 * with the list of all changes; one of them chosen shows that change alone. "Read up to here" is pressed by the person: opening a
 * section says nothing about reading it.
 */

import { apiGet, apiPost } from "./api";
import { dateText, sinceText } from "./since-read-i18n";
import { changedLines, countPlaces, type ChangedLine, type Piece } from "./since-read-lines";

interface Step {
  at: number;
  version: string;
  by: { name: string; me: boolean; agent: boolean }[];
}

interface History {
  read: string | null;
  steps: Step[];
  pieces: Piece[];
}

/** The open text, for who may change it. */
export interface OpenText {
  /** Null: it is only shown. */
  text(): string | null;
  replace(text: string): boolean;
}

export class SinceRead {
  private readonly line = document.createElement("div");
  private readonly words = document.createElement("span");
  private pane: HTMLElement | null = null;
  private path: string | null = null;
  private asked = 0;
  private shown = 0;

  private note = "";
  /** The pane shows the list of changes, not the text of one. */
  private listed = false;

  constructor(
    before: HTMLElement,
    showPane: () => void,
    private readonly open: OpenText,
  ) {
    this.line.className = "since-read-line";
    this.line.setAttribute("role", "status");
    this.line.hidden = true;
    const show = button("show", "btn btn-sm");
    show.addEventListener("click", showPane);
    this.line.append(this.words, show);
    before.before(this.line);
  }

  /** Another section is on the screen. */
  async opened(path: string): Promise<void> {
    if (path !== this.path) this.note = "";
    this.path = path;
    this.line.hidden = true;
    const asked = ++this.asked;
    try {
      let history = await this.ask(path);
      // The text of the first visit is what later changes are compared with.
      if (history.read === null && history.steps.length) history = await this.mark(path, history);
      if (asked !== this.asked) return;
      this.draw(history);
    } catch (error) {
      if (asked === this.asked) this.fail(error);
    }
  }

  /** The open text was saved. */
  saved(): void {
    if (this.note && this.path) void this.opened(this.path);
  }

  /** The pane shows what is new for this person. */
  showNews(): void {
    if (this.pane?.isConnected) this.render(this.pane);
  }

  /** The History pane was opened, in this element. */
  render(pane: HTMLElement, listed = false): void {
    this.note = "";
    this.listed = listed;
    this.pane = pane;
    pane.replaceChildren();
    if (this.path) void this.opened(this.path);
  }

  private ask(path: string, since = ""): Promise<History> {
    const query = `path=${encodeURIComponent(path)}` + (since && `&since=${encodeURIComponent(since)}`);
    return apiGet<History>(`api/history?${query}`);
  }

  private mark(path: string, { steps }: History): Promise<History> {
    return apiPost<History>("api/history", { path, version: steps[steps.length - 1].version });
  }

  private fail(error: unknown): void {
    const mayNot = (error as { status?: number }).status === 403;
    if (!mayNot) console.error("[writer] changes since the last reading", error);
    this.pane?.replaceChildren(element("p", "insert-panel-empty", sinceText(mayNot ? "mayNot" : "failed")));
  }

  private draw(history: History): void {
    const { steps, pieces } = history;
    // What a person wrote alone is no news for them.
    const byOthers = (step: number): boolean => !steps[step].by.length || steps[step].by.some(({ me, agent }) => !me || agent);
    const news = countPlaces(pieces, byOthers);
    this.words.textContent = sinceText(news === 1 ? "changedOne" : "changed", { n: news });
    this.line.hidden = news === 0;
    if (!this.pane?.isConnected) return;
    if (this.listed) this.drawList(this.pane, history, news);
    else this.drawPane(this.pane, history, history.read);
  }

  /** Every change, the newest on top: who and when. */
  private drawList(pane: HTMLElement, { steps }: History, news: number): void {
    const head = element("div", "since-read-head");
    head.append(element("h3", "", sinceText("list")));
    head.append(element("p", "", sinceText(news > 1 ? "changed" : news ? "changedOne" : "none", { n: news })));
    if (news) {
      const show = button("show", "btn btn-primary");
      show.addEventListener("click", () => this.showNews());
      head.append(show);
    }
    const list = element("ol", "since-read-steps");
    for (let number = steps.length - 1; number > 0; number -= 1) {
      const row = element("button", "since-read-step") as HTMLButtonElement;
      row.type = "button";
      row.append(element("strong", "", namesOf(steps[number])), element("span", "", dateText(steps[number].at)));
      row.addEventListener("click", () => void this.showStep(number));
      const item = element("li");
      item.append(row);
      list.append(item);
    }
    pane.replaceChildren(head, list);
  }

  /** One change alone, compared with the text before it. */
  private async showStep(number: number): Promise<void> {
    if (!this.path) return;
    const asked = ++this.asked;
    try {
      const { steps } = await this.ask(this.path);
      const since = steps[number - 1]?.version;
      if (!since || asked !== this.asked) return;
      const history = await this.ask(this.path, since);
      if (asked !== this.asked || !this.pane?.isConnected) return;
      this.listed = false;
      this.drawPane(this.pane, history, since, number);
    } catch (error) {
      if (asked === this.asked) this.fail(error);
    }
  }

  private toList(): HTMLElement {
    const press = button("all", "btn btn-sm since-read-all");
    press.addEventListener("click", () => {
      if (this.pane) this.render(this.pane, true);
    });
    return press;
  }

  private drawPane(pane: HTMLElement, history: History, since: string | null, only?: number): void {
    const { steps, pieces, read } = history;
    const start = only === undefined ? steps.map(({ version }) => version).lastIndexOf(since ?? "") : only - 1;
    const chosen = (step: number): boolean => only === undefined || step === only;
    const places = countPlaces(pieces, chosen);
    const own = only === undefined && since === read;
    const words = ["none", "changedOne", "changed"] as const;
    const head = element("div", "since-read-head");
    head.append(this.toList());
    if (only !== undefined) {
      head.append(element("h3", "", `${namesOf(steps[only])} · ${dateText(steps[only].at)}`));
      if (!places) head.append(element("p", "", sinceText("overwritten")));
    } else head.append(element("h3", "", sinceText(places > 1 ? words[2] : words[places], { n: places })));
    if (steps[start] && only === undefined) {
      head.append(element("p", "", sinceText("lastRead", { when: dateText(steps[start].at) })));
    }
    const list = element("div", "since-read-list");
    changedLines(pieces)
      .filter((line) => line.steps.some(chosen))
      .forEach((line) => list.append(...this.lineOf(line, steps)));
    const buttons = element("div", "since-read-buttons");
    const next = button("next", "btn btn-secondary");
    next.hidden = places < 2;
    next.addEventListener("click", () => this.goToNext(list));
    const done = button("read", "btn btn-primary");
    done.hidden = !own || read === steps[steps.length - 1]?.version;
    done.addEventListener("click", () => void this.readUpToHere(history));
    buttons.append(next, done);
    const back = this.backTo(steps[start], history);
    const note = this.note ? [element("p", "since-read-note", this.note)] : [];
    this.shown = -1;
    pane.replaceChildren(head, ...note, list, buttons, ...back);
  }

  /** The button that brings an earlier text back, through the editor: undo works, and it is saved as typed. */
  private backTo(step: Step | undefined, { pieces }: History): HTMLElement[] {
    const now = pieces.filter(({ kind }) => kind !== "gone").map(({ text }) => text).join("");
    const then = pieces.filter(({ kind }) => kind !== "new").map(({ text }) => text).join("");
    if (!step || now === then || this.open.text() === null) return [];
    const press = button("back", "btn btn-secondary");
    press.textContent = sinceText("back", { when: dateText(step.at) });
    press.addEventListener("click", () => {
      const same = this.open.text() === now;
      this.note = sinceText(same && this.open.replace(then) ? "wentBack" : "typed");
      if (!same && this.path) void this.opened(this.path);
    });
    const box = element("div", "since-read-buttons");
    box.append(press);
    return [box];
  }

  private lineOf({ pieces, steps: numbers, gap }: ChangedLine, steps: Step[]): HTMLElement[] {
    const text = element("p", "since-read-text");
    for (const { text: words, kind } of pieces) {
      const tag = kind === "new" ? "ins" : kind === "gone" ? "del" : "span";
      text.append(element(tag, "", words.replace(/\n$/, "")));
    }
    const last = steps[numbers[numbers.length - 1]];
    const who = [...new Set(numbers.flatMap((number) => steps[number].by.map(nameOf)))];
    const by = element("p", "since-read-by", `${who.join(", ") || sinceText("somebody")} · ${dateText(last.at)}`);
    return [...(gap ? [element("p", "since-read-gap", sinceText("left"))] : []), text, by];
  }

  private goToNext(list: HTMLElement): void {
    const places = list.querySelectorAll<HTMLElement>(".since-read-text");
    this.shown = (this.shown + 1) % places.length;
    places.forEach((place, number) => place.classList.toggle("is-here", number === this.shown));
    places[this.shown].scrollIntoView({ block: "center" });
  }

  private async readUpToHere(history: History): Promise<void> {
    if (!this.path) return;
    const asked = ++this.asked;
    try {
      const marked = await this.mark(this.path, history);
      if (asked === this.asked) this.draw(marked);
    } catch (error) {
      if (asked === this.asked) this.fail(error);
    }
  }
}

function namesOf({ by }: Step): string {
  return [...new Set(by.map(nameOf))].join(", ") || sinceText("somebody");
}

/** An agent writes for a person, and never passes for one. */
function nameOf({ name, me, agent }: Step["by"][number]): string {
  const person = me ? sinceText("you") : name || sinceText("somebody");
  return agent ? sinceText("agentOf", { name: person }) : person;
}

function element(tag: string, className = "", text = ""): HTMLElement {
  const made = document.createElement(tag);
  if (className) made.className = className;
  made.textContent = text;
  return made;
}

function button(word: Parameters<typeof sinceText>[0], className: string): HTMLButtonElement {
  const made = element("button", className, sinceText(word)) as HTMLButtonElement;
  made.type = "button";
  return made;
}
