/**
 * The line above the PDF: which sections are not in it, because nothing is
 * written there yet. Each name opens the place to write it.
 */

import { leftOutSections, type LeftOutSection } from "./api";

const STRINGS = {
  en: {
    before: "Not in the finished PDF, because nothing is written there yet: ",
    between: ", ",
    after: ".",
    keep: ' To print a sample text as it is, add the line "%% keep" under its heading.',
  },
  ja: {
    before: "まだ書かれていないため、完成版のPDFに入らない節：",
    between: "、",
    after: "。",
    keep: "見本の文をそのまま載せるには、見出しの下に「%% keep」の行を加えます。",
  },
} as const;

export class LeftOutLine {
  private readonly element: HTMLElement;
  private asked = 0;
  /** The files of the sections that nobody has written yet. */
  files: string[] = [];

  constructor(
    before: HTMLElement,
    private readonly open: (file: string) => void,
  ) {
    this.element = document.createElement("p");
    this.element.className = "left-out-line";
    this.element.setAttribute("role", "status");
    this.element.hidden = true;
    before.before(this.element);
  }

  async refresh(docType: string): Promise<void> {
    const asked = ++this.asked;
    let sections: LeftOutSection[] = [];
    try {
      sections = (await leftOutSections(docType)).sections;
    } catch (error) {
      console.error("[writer] left-out sections", error);
    }
    if (asked !== this.asked) return;
    this.files = sections.map((section) => section.file);
    this.show(sections);
  }

  private show(sections: LeftOutSection[]): void {
    const japanese = document.documentElement.lang.toLowerCase().startsWith("ja");
    const words = STRINGS[japanese ? "ja" : "en"];
    const names = sections.flatMap((section, index) => [
      ...(index ? [words.between] : []),
      this.name(section),
    ]);
    this.element.replaceChildren(words.before, ...names, words.after, words.keep);
    this.element.hidden = sections.length === 0;
  }

  private name(section: LeftOutSection): HTMLButtonElement {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "left-out-name";
    button.textContent = section.title;
    button.addEventListener("click", () => this.open(section.file));
    return button;
  }
}
