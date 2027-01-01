/**
 * A section without a text in the chosen language: the original is shown and
 * cannot be changed, and one button makes the file of the translation.
 */

import { fileServer, languageOfText } from "./file-server";
import {
  bothLanguages,
  paperLanguageText as text,
  type PaperLanguageWord,
} from "./paper-language-i18n";
import { FileChangedError, NO_FILE } from "./save-queue";

/** One line above the text, with one button. It is on the page from its first words on. */
export class PaperLine {
  readonly element: HTMLElement;
  private readonly words: HTMLElement;
  private readonly buttons: HTMLElement;

  constructor(
    name: string,
    private readonly before: HTMLElement,
  ) {
    this.element = document.createElement("div");
    this.element.className = `changed-file-line ${name}`;
    this.element.hidden = true;
    this.words = document.createElement("p");
    this.words.className = "changed-file-words";
    this.words.setAttribute("role", "status");
    this.buttons = document.createElement("div");
    this.buttons.className = "changed-file-buttons";
    this.element.append(this.words, this.buttons);
  }

  show(
    words: string,
    word: PaperLanguageWord,
    onClick: () => void | Promise<void>,
    values: Record<string, string> = {},
  ): void {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-sm";
    button.dataset.choice = word;
    button.textContent = text(word, values);
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await onClick();
      } catch (error) {
        console.error("[writer] paper language", error);
        this.words.textContent = text("failed");
        button.disabled = false;
      }
    });
    this.words.textContent = words;
    this.buttons.replaceChildren(button);
    if (!this.element.isConnected) this.before.before(this.element);
    this.element.hidden = false;
  }

  hide(): void {
    this.element.hidden = true;
  }
}

/** The original as comments, below one sentence that says what they are. */
export function asComments(original: string, language: string, of: string): string {
  const lines = original.split("\n").map((line) => (line.trim() ? `% ${line}` : ""));
  return [`% ${text("mayBeDeleted", bothLanguages(language, of))}`, "", ...lines].join("\n");
}

/**
 * Make the file of a translation from the original as it is saved now. The
 * path of the file, also when somebody else made it first: theirs stays.
 */
export async function makeTranslation(
  path: string,
  language: string,
  original: string,
): Promise<string> {
  const saved = await fileServer.read(path);
  if (!saved) throw new Error("The original is gone");
  const own = `languages/${language}/${path}`;
  languageOfText.set(own, language);
  const begin = asComments(saved.content, language, original);
  try {
    await fileServer.save(own, begin, NO_FILE);
  } catch (error) {
    if (!(error instanceof FileChangedError)) throw error;
  }
  return own;
}
