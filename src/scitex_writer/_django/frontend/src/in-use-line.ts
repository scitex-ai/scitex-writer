/**
 * The line above the text that says who is editing the file now, with the way
 * to take over. It asks once before it does.
 */

import type { CutOff, Hold } from "./editing-now";
import { isMobileViewport } from "./mobile";
import { showWithIcon } from "./phone-icons";
import { changedFileText as text, type ChangedFileWord } from "./changed-file-i18n";

export interface InUseChoices {
  takeOver(): Promise<void>;
  /** Save the own text beside the file. */
  keepCopy(): Promise<void>;
  signIn(): void;
}

export class InUseLine {
  readonly element: HTMLElement;
  private readonly words: HTMLElement;
  private readonly buttons: HTMLElement;
  private shown = "";

  constructor(private readonly choices: InUseChoices) {
    this.element = document.createElement("div");
    this.element.className = "changed-file-line in-use-line";
    this.element.hidden = true;
    this.words = document.createElement("p");
    this.words.className = "changed-file-words";
    this.words.setAttribute("role", "status");
    this.buttons = document.createElement("div");
    this.buttons.className = "changed-file-buttons";
    this.element.append(this.words, this.buttons);
  }

  /** `lost`: it was open for writing here. `unsaved`: there is own text. */
  show(hold: Hold, lost: boolean, unsaved: boolean): void {
    // Told again every few seconds: a question that is open stays, and a
    // screen reader reads the line once.
    const { yourself, kind, name, since } = hold;
    const now = JSON.stringify([yourself, kind, name, since, lost, unsaved]);
    if (now === this.shown) return;
    this.shown = now;
    this.say(lost ? lostWords(hold) : heldWords(hold));
    this.element.classList.remove("cut-off");
    this.element.classList.toggle("needs-choice", lost || unsaved);
    this.offer(hold, unsaved);
    this.element.hidden = false;
  }

  /** Who is editing is not known now. `heardAt`: the last answer, in ms. */
  showCutOff(why: CutOff, heardAt: number): void {
    if (why === this.shown) return;
    this.shown = why;
    const signedOut = why === "signed out";
    if (signedOut) this.say(text("signedOut"));
    else if (why === "somebody else") this.say(text("somebodyElse"));
    else this.say(text("noAnswer", { time: clock(new Date(heardAt)) }));
    this.element.classList.add("cut-off");
    this.element.classList.toggle("needs-choice", signedOut);
    this.buttons.replaceChildren(
      ...(signedOut ? [this.button("signIn", () => this.choices.signIn())] : []),
    );
    this.element.hidden = false;
  }

  private say(words: string): void {
    if (isMobileViewport()) showWithIcon(this.words, "inUse", words);
    else this.words.textContent = words;
  }

  hide(): void {
    this.shown = "";
    this.element.classList.remove("cut-off");
    this.element.hidden = true;
    this.words.textContent = "";
    this.buttons.replaceChildren();
  }

  private offer(hold: Hold, unsaved: boolean): void {
    const buttons = [this.button("takeOver", () => this.ask(hold, unsaved))];
    if (unsaved) {
      buttons.push(this.button("keepCopy", () => this.run(this.choices.keepCopy)));
    }
    this.buttons.replaceChildren(...buttons);
  }

  private ask(hold: Hold, unsaved: boolean): void {
    const question = document.createElement("span");
    question.className = "changed-file-question";
    question.textContent = askWords(hold);
    const cancel = this.button("cancel", () => this.offer(hold, unsaved));
    this.buttons.replaceChildren(
      question,
      this.button("sureYes", () => this.run(this.choices.takeOver)),
      cancel,
    );
    cancel.focus();
  }

  private async run(action: () => Promise<void>): Promise<void> {
    for (const button of this.buttons.querySelectorAll("button")) button.disabled = true;
    try {
      await action();
    } catch (error) {
      console.error("[writer] file in use", error);
      this.words.textContent = text("failed");
    } finally {
      // The other one may still have it: then the line stays, and the choice.
      for (const button of this.buttons.querySelectorAll("button")) button.disabled = false;
    }
  }

  private button(word: ChangedFileWord, onClick: () => unknown): HTMLButtonElement {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-sm";
    button.dataset.choice = word;
    button.textContent = text(word);
    button.addEventListener("click", () => void onClick());
    return button;
  }
}

function heldWords(hold: Hold): string {
  const { name } = hold;
  const time = clock(new Date(hold.since * 1000));
  if (hold.kind === "ai") return text(name ? "inUseByAgentFor" : "inUseByAgent", { name, time });
  if (hold.yourself) return text("inUseByYourself", { time });
  return text(name ? "inUseBy" : "inUse", { name, time });
}

/** The reader's own clock, with the day when that is not today. */
function clock(at: Date): string {
  const today = at.toDateString() === new Date().toDateString();
  return at.toLocaleString(document.documentElement.lang || undefined, {
    ...(today ? {} : { month: "short", day: "numeric" }),
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
}

function askWords(hold: Hold): string {
  if (hold.kind === "ai") return text("askAgent");
  if (hold.yourself) return text("askYourself");
  return text(hold.name ? "askPerson" : "askSomebody", { name: hold.name });
}

function lostWords(hold: Hold): string {
  if (hold.yourself && hold.kind === "person") return text("lostToYourself");
  if (hold.kind === "ai") return text("lostToAgent");
  return text(hold.name ? "lostTo" : "lostToSomebody", { name: hold.name });
}
