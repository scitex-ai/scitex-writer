/**
 * The line above the PDF: what is shown was made before the last change of the
 * text. Its button makes it again.
 */

const STRINGS = {
  en: { words: "This page shows an older text.", again: "Refresh" },
  ja: { words: "この表示は古い内容です。", again: "更新" },
} as const;

export class OlderTextLine {
  private readonly element = document.createElement("p");

  constructor(before: HTMLElement, again: () => void) {
    const japanese = document.documentElement.lang.toLowerCase().startsWith("ja");
    const words = STRINGS[japanese ? "ja" : "en"];
    const button = document.createElement("button");
    button.type = "button";
    button.className = "left-out-name";
    button.textContent = words.again;
    button.addEventListener("click", again);
    this.element.className = "older-text-line";
    this.element.setAttribute("role", "status");
    this.element.hidden = true;
    this.element.append(words.words, " ", button);
    before.before(this.element);
  }

  show(older: boolean): void {
    this.element.hidden = !older;
  }
}
