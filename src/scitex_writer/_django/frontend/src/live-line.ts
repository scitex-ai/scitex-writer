/**
 * The line above the text while others are in it: their names, a button that
 * hides the cursors of agents on this screen, and a word when the line is cut.
 */

import { keptTextAddress } from "./api";
import { liveText, timeOf } from "./live-i18n";
import type { LiveState, Writer } from "./live-text";

/** A name at a cursor lies over the line above: it goes this long after the cursor moved. */
const NAME_MS = 2000;
const HIDDEN = "scitex-writer.agents-cursors-hidden";
/** So many overwrites are told side by side. */
const TOLD = 3;
/** The newest kept text this person has seen the line of. */
const SEEN = "scitex-writer.kept-text-seen:";

export class LiveLine {
  private readonly element = document.createElement("div");
  private readonly names = document.createElement("span");
  private readonly button = document.createElement("button");
  private readonly words = document.createElement("p");
  private readonly copy = document.createElement("div");
  /** The kept texts the line tells of now, the newest last. */
  private told: string[] = [];
  private readonly cursors = document.createElement("style");
  private writers = new Map<number, Writer>();
  private own = 0;
  private state: LiveState = "saved";
  private reads = false;
  /** When each cursor moved last, and whether it is so far right that its name goes to the left. */
  private readonly moves = new Map<number, { at: string; time: number; right: boolean }>();
  private nameTimer = 0;
  private agentsHidden = remembered(HIDDEN) === "1";

  constructor(before: HTMLElement) {
    this.element.className = "live-line";
    this.element.hidden = true;
    this.names.className = "live-names";
    this.button.type = "button";
    this.button.className = "btn btn-secondary live-agents";
    this.button.addEventListener("click", () => this.hideOrShow());
    this.words.setAttribute("role", "status");
    this.copy.className = "live-kept";
    this.copy.hidden = true;
    this.element.append(this.names, this.button, this.words, this.copy);
    before.before(this.element);
    document.head.append(this.cursors);
  }

  show(writers: Map<number, Writer>, own: number): void {
    this.writers = writers;
    this.own = own;
    this.follow();
    this.element.dataset.live = "1";
    this.draw();
  }

  say(state: LiveState): void {
    this.state = state;
    this.sayWords();
  }

  /** The text cannot be changed by this person: without a word it would only seem broken. */
  onlyReads(yes: boolean): void {
    if (yes === this.reads) return;
    this.reads = yes;
    this.sayWords();
  }

  private sayWords(): void {
    const { state } = this;
    const well = state === "saved" || state === "saving";
    this.words.textContent = !well ? liveText(state) : this.reads ? liveText("onlyReads") : "";
    this.draw();
  }

  /** It tells of removed words: beside that nothing says that all is well. */
  get tells(): boolean {
    return this.told.length > 0;
  }

  /**
   * Words another program removed: when, and where they are. Each time anew, and
   * each until it is read, closed, or back in the text. True when this one was
   * not told yet.
   */
  kept(path: string, name: string, changed: () => void): boolean {
    if (!name || name <= remembered(seenKey(path)) || this.told.includes(name)) return false;
    this.told = [...this.told, name].slice(-TOLD);
    this.tell(path, changed);
    return true;
  }

  /** What was removed then stands in the text again: of that there is nothing to tell. */
  textIsBack(path: string, name: string, changed: () => void): void {
    this.told = this.told.filter((one) => one !== name);
    this.tell(path, changed);
  }

  private tell(path: string, changed: () => void): void {
    const { told } = this;
    const end = (last: string, left: string[]): void => {
      if (last > remembered(seenKey(path))) remember(seenKey(path), last);
      this.told = left;
      this.tell(path, changed);
      changed();
    };
    const words = document.createElement("p");
    const comma = document.documentElement.lang.startsWith("ja") ? "、" : ", ";
    words.textContent = liveText("kept", { time: told.map(timeOf).join(comma) });
    words.setAttribute("role", "alert");
    const links = told.map((name) => {
      const show = document.createElement("a");
      show.className = "btn btn-sm";
      show.href = keptTextAddress(path, name);
      show.target = "_blank";
      show.rel = "noopener";
      show.textContent = liveText("showKept", { time: timeOf(name) });
      // A moment later, so that the link still opens.
      show.addEventListener("click", () =>
        window.setTimeout(() => end(name, this.told.filter((one) => one !== name))),
      );
      return show;
    });
    const close = document.createElement("button");
    close.type = "button";
    close.className = "btn btn-sm";
    close.textContent = liveText("close");
    close.addEventListener("click", () => end(told[told.length - 1], []));
    this.copy.replaceChildren(words, ...links, close);
    this.copy.hidden = told.length === 0;
    this.draw();
  }

  hide(): void {
    this.told = [];
    this.copy.hidden = true;
    this.writers = new Map();
    this.moves.clear();
    delete this.element.dataset.live;
    this.state = "saved";
    this.reads = false;
    this.sayWords();
  }

  private hideOrShow(): void {
    this.agentsHidden = !this.agentsHidden;
    remember(HIDDEN, this.agentsHidden ? "1" : "");
    this.draw();
  }

  private draw(): void {
    const others = [...this.writers].filter(([id]) => id !== this.own);
    const lead = document.createElement("span");
    lead.textContent = liveText("alsoHere");
    this.names.replaceChildren(
      ...(others.length ? [lead] : []),
      ...others.map(([, writer]) => {
        const name = document.createElement("b");
        name.textContent = shownName(writer);
        name.style.background = writer.color;
        return name;
      }),
    );
    this.button.hidden = !others.some(([, writer]) => writer.agent);
    this.button.textContent = liveText(this.agentsHidden ? "showAgents" : "hideAgents");
    this.words.hidden = !this.words.textContent;
    this.element.hidden = others.length === 0 && this.words.hidden && this.copy.hidden;
    this.cursors.textContent = others.map(([id, writer]) => this.cursor(id, writer)).join("\n");
  }

  /** The editor draws a cursor anew at every letter of anybody: only a move brings its name back. */
  private follow(): void {
    for (const id of this.moves.keys()) if (!this.writers.has(id)) this.moves.delete(id);
    let moved = false;
    for (const [id, { at }] of this.writers) {
      const before = this.moves.get(id);
      if (before?.at === at) continue;
      this.moves.set(id, { at, time: Date.now(), right: before?.right ?? false });
      moved = true;
    }
    if (!moved) return;
    window.clearTimeout(this.nameTimer);
    this.nameTimer = window.setTimeout(() => this.draw(), NAME_MS);
    // The editor has drawn the cursor at its new place by the second picture.
    requestAnimationFrame(() => requestAnimationFrame(() => this.turnNames()));
  }

  /** In the right half of the editor a name would end outside of it. */
  private turnNames(): void {
    let turned = false;
    for (const [id, move] of this.moves) {
      const head = document.querySelector(`.yRemoteSelectionHead-${id}`);
      const editor = head?.closest(".monaco-editor")?.getBoundingClientRect();
      if (!head || !editor) continue;
      const right = head.getBoundingClientRect().left > editor.left + editor.width / 2;
      turned ||= right !== move.right;
      move.right = right;
    }
    if (turned) this.draw();
  }

  private cursor(id: number, writer: Writer): string {
    const { color, agent } = writer;
    const move = this.moves.get(id);
    const head = `.yRemoteSelectionHead-${id}`;
    if (agent && this.agentsHidden) return `${head}, .yRemoteSelection-${id} { display: none; }`;
    const named = move !== undefined && Date.now() - move.time < NAME_MS;
    // JSON's escapes are not those of CSS: a backslash or a quote goes by number.
    const shown = Array.from(shownName(writer), (letter) =>
      /[\p{L}\p{N} ().-]/u.test(letter) ? letter : `\\${letter.codePointAt(0)!.toString(16)} `,
    ).join("");
    return `.yRemoteSelection-${id} { background: ${color}33; }
${head} { border-color: ${color}; }
${named ? `${head}::after { content: "${shown}"; background: ${color}; ${move.right ? "right" : "left"}: -2px; }` : ""}`;
  }
}

/** An agent writes for a person, and never passes for one. */
function shownName({ name, agent }: Writer): string {
  if (agent) return name ? liveText("agentOf", { name }) : liveText("agent");
  return name || liveText("somebody");
}

function remembered(key: string): string {
  try {
    return window.localStorage.getItem(key) ?? "";
  } catch {
    return "";
  }
}

function remember(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // Then it holds until the page is loaded again.
  }
}

const seenKey = (path: string): string => SEEN + keptTextAddress(path, "");
