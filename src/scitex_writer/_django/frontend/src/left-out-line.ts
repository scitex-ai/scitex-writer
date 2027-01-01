/**
 * The line above the PDF: so many sections are not in it, because nothing is
 * written there yet. Who wants to know which ones asks for their names; each
 * name opens the place to write it.
 */

import { leftOutSections, type LeftOutSection } from "./api";
import { sectionNameInPageLanguage } from "./front-matter-i18n";

const STRINGS = {
  en: {
    one: "1 section is still empty (not in the PDF)",
    some: "{n} sections are still empty (not in the PDF)",
    showOne: "Show it",
    show: "Show them",
  },
  ja: {
    one: "まだ空の章が 1 つあります（PDF には出ません）",
    some: "まだ空の章が {n} つあります（PDF には出ません）",
    showOne: "章を見る",
    show: "章を見る",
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
    const one = sections.length === 1;
    const names = document.createElement("span");
    names.className = "left-out-names";
    names.hidden = true;
    names.append(...sections.map((section) => this.name(section)));
    const show = document.createElement("button");
    show.type = "button";
    show.className = "left-out-show";
    show.textContent = one ? words.showOne : words.show;
    show.setAttribute("aria-expanded", "false");
    show.addEventListener("click", () => {
      names.hidden = !names.hidden;
      show.setAttribute("aria-expanded", String(!names.hidden));
    });
    const said = (one ? words.one : words.some).replace("{n}", String(sections.length));
    this.element.replaceChildren(said, show, names);
    this.element.hidden = sections.length === 0;
  }

  private name(section: LeftOutSection): HTMLButtonElement {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "left-out-name";
    const known = section.title.trim().toLowerCase().replace(/ /g, "_");
    button.textContent = sectionNameInPageLanguage(known) ?? section.title;
    button.addEventListener("click", () => this.open(section.file));
    return button;
  }
}
