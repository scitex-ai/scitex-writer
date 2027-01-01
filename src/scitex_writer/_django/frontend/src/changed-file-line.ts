/**
 * The line above the text: "this file was changed somewhere else", with what
 * the person can do. No window: the own text stays readable and editable.
 */

import type { Conflict } from "./save-queue";
import { changedFileText as text, type ChangedFileWord } from "./changed-file-i18n";

export interface ChangedFileChoices {
  compare(): Promise<void>;
  keepCopy(): Promise<void>;
  takeTheirs(): Promise<void>;
  /** The file is gone: save the own text under its name again. */
  saveAgain(): Promise<void>;
  /** True when the page says by itself why something failed: the sign-in has ended. */
  failed(error: unknown): boolean;
}

export class ChangedFileLine {
  readonly element: HTMLElement;
  private readonly words: HTMLElement;
  private readonly buttons: HTMLElement;
  private conflict: Conflict | null = null;

  constructor(private readonly choices: ChangedFileChoices) {
    this.element = document.createElement("div");
    this.element.className = "changed-file-line";
    this.element.hidden = true;
    this.words = document.createElement("p");
    this.words.className = "changed-file-words";
    this.words.setAttribute("role", "status");
    this.buttons = document.createElement("div");
    this.buttons.className = "changed-file-buttons";
    this.element.append(this.words, this.buttons);
  }

  showConflict(conflict: Conflict): void {
    this.conflict = conflict;
    this.element.classList.add("needs-choice");
    this.words.textContent = conflict.missed
      ? text(conflict.shorter ? "shorter" : "missed")
      : sentences(reason(conflict), text(conflict.kept ? "kept" : "notKept"));
    this.offer(conflict);
    this.element.hidden = false;
  }

  /** One more sentence in front of what the line says. */
  addBefore(sentence: string): void {
    this.words.textContent = sentences(sentence, this.words.textContent ?? "");
  }

  /** The choice was put off. */
  showAgain(): void {
    if (this.conflict) this.showConflict(this.conflict);
  }

  /** Something to know, nothing to decide. `open` shows the file it names, or does `word`. */
  showNotice(
    notice: string,
    open?: () => unknown,
    word: ChangedFileWord = "openCopy",
    dismissible = true,
  ): void {
    this.element.classList.remove("needs-choice");
    this.words.textContent = notice;
    this.buttons.replaceChildren(
      ...(open ? [this.button(word, open)] : []),
      ...(dismissible ? [this.button("close", () => this.hide())] : []),
    );
    this.element.hidden = false;
  }

  hide(): void {
    this.element.hidden = true;
  }

  private offer(conflict: Conflict): void {
    const { compare, saveAgain, keepCopy, takeTheirs } = this.choices;
    const first = conflict.gone
      ? this.button("saveAgain", () => this.run(conflict, saveAgain))
      : this.button("compare", () => this.run(conflict, compare));
    this.buttons.replaceChildren(
      // Nothing of `shorter` can go in, so there is nothing to compare.
      ...(conflict.shorter ? [] : [first]),
      this.button("keepCopy", () => this.run(conflict, keepCopy), "btn-primary"),
      this.button(conflict.gone || conflict.missed ? "giveUp" : "takeTheirs", () =>
        this.ask(conflict, takeTheirs),
      ),
    );
  }

  /** The own text goes away, so once more in the same line. */
  private ask(conflict: Conflict, action: () => Promise<void>): void {
    const question = document.createElement("span");
    question.className = "changed-file-question";
    question.textContent = text(conflict.missed ? "sureMissed" : conflict.gone ? "sureGiveUp" : "sureTake");
    const cancel = this.button("cancel", () => this.offer(conflict));
    this.buttons.replaceChildren(
      question,
      this.button("sureYes", () => this.run(conflict, action)),
      cancel,
    );
    cancel.focus();
  }

  private async run(conflict: Conflict, action: () => Promise<void>): Promise<void> {
    for (const button of this.buttons.querySelectorAll("button")) button.disabled = true;
    try {
      await action();
    } catch (error) {
      console.error("[writer] changed file", error);
      this.showConflict(conflict);
      if (!this.choices.failed(error)) this.addBefore(text("failed"));
    }
  }

  private button(word: ChangedFileWord, onClick: () => unknown, look = ""): HTMLButtonElement {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `btn btn-sm ${look}`.trim();
    button.dataset.choice = word;
    button.textContent = text(word);
    button.addEventListener("click", () => void onClick());
    return button;
  }
}

/** Japanese has no space between sentences. */
function sentences(...parts: string[]): string {
  return parts.join(" ").replace(/。 /g, "。");
}

function reason(conflict: Conflict): string {
  if (conflict.gone) return text("gone");
  const { kind, name } = conflict.changedBy;
  if (kind === "person" && name) return text("changedByPerson", { name });
  return text(kind === "ai" ? "changedByAi" : "changed");
}
