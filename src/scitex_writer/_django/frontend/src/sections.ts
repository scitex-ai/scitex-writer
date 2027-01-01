/**
 * Section dropdown — render the doc-type's .tex sections as a <select>,
 * matching the scitex.ai/apps/writer layout: two adjacent dropdowns, one
 * for doc type, one for section. Selecting loads the file into the editor.
 */

import type { SectionEntry } from "./api";
import { listSections } from "./api";
import { controlsTranslate } from "./controls-i18n";
import { sectionNameInPageLanguage } from "./front-matter-i18n";
import { changedFileText } from "./changed-file-i18n";
import { MOBILE_BREAKPOINT } from "./mobile";
import { languageOfPath, originalPath } from "./paper-language";
import { languageInWords } from "./paper-language-i18n";
import { inPaperOrder } from "./section-order";
import { dateText, sinceText } from "./since-read-i18n";
import { bothLengths, lengthOf, lengthText } from "./text-length";
import type { WholeRow } from "./whole-paper";

/** The entry for the whole paper; no section has this path. */
const WHOLE = "*";

type SectionSelectHandler = (section: SectionEntry) => void;

export interface SectionTabsOptions {
  /**
   * Second render target for the SAME sections — writer's mobile Files pane
   * (`#writer-mobile-section-list`), where a vertical list of 44px rows beats a
   * dropdown. It renders from this instance's one fetch and shares its active
   * state, so the phone list cannot drift from the desktop dropdown.
   */
  listContainer?: HTMLElement;
  /** The whole paper was chosen (its rows, also after a new listing), or a section again (null). */
  onWhole?(whole: { title: string; rows: WholeRow[] } | null, chosenNow: boolean): void;
  /** The sections could not be listed; the earlier list stays. */
  onFailed?(error: unknown): void;
}

export class SectionTabs {
  private container: HTMLElement;
  private onSelect: SectionSelectHandler;
  private select: HTMLSelectElement;
  /** Beside the dropdown: who changed the open section last. The phone's rows say it themselves. */
  private readonly lastNote = document.createElement("small");
  private soon = 0;
  private listContainer: HTMLElement | null;
  private readonly options: SectionTabsOptions;
  private active: SectionEntry | null = null;
  private whole = false;
  private sections: SectionEntry[] = [];
  /** As the server lists them. */
  private given: SectionEntry[] = [];
  private docType = "";
  /** The language whose texts are listed; "" for the original. */
  language = "";
  /** The original's own language, when the paper names it. */
  original = "";

  constructor(
    container: HTMLElement,
    onSelect: SectionSelectHandler,
    options: SectionTabsOptions = {},
  ) {
    this.container = container;
    this.onSelect = onSelect;
    this.listContainer = options.listContainer ?? null;
    this.options = options;

    this.select = document.createElement("select");
    this.select.className = "writer-select writer-section-select";
    this.select.title = controlsTranslate("section");
    this.select.setAttribute("aria-label", controlsTranslate("section"));
    this.select.addEventListener("change", () => this.handleChange());
    this.container.innerHTML = "";
    this.lastNote.className = "writer-open-section-last";
    this.container.append(this.select, this.lastNote);
  }

  /** The section with this name, as an address has it. */
  named(name: string): SectionEntry | null {
    return this.sections.find((s) => s.name === name) ?? null;
  }

  /** List the sections and open the first, or `name`. False when there is none. */
  async load(docType: string, name = ""): Promise<boolean> {
    await this.refresh(docType);
    return this.openFirst(name);
  }

  /** Open the first listed section, or `name`. False when there is none. */
  openFirst(name = ""): boolean {
    const first = this.named(name) ?? this.sections[0];
    if (first) this.chooseSection(first);
    return this.sections.length > 0;
  }

  /** The section `path` in the language listed now, if there is one. */
  sameSection(path: string): SectionEntry | null {
    const original = originalPath(path);
    return this.sections.find((s) => originalPath(s.path) === original) ?? null;
  }

  /** List the sections anew; the open one stays open. False without an answer. */
  async refresh(docType: string): Promise<boolean> {
    try {
      const response = await listSections(docType, this.language);
      this.given = response.sections;
      this.docType = docType;
    } catch (err) {
      console.error("[sections] failed to load", err);
      this.options.onFailed?.(err);
      return false;
    }
    this.arrange();
    return true;
  }

  /** After a save: several in a row ask once. */
  renewSoon(): void {
    window.clearTimeout(this.soon);
    this.soon = window.setTimeout(() => void this.renew(), 2000);
  }

  /** Who changed what may be new. Without an answer the list stays as it is. */
  async renew(): Promise<void> {
    const { docType, language } = this;
    try {
      const { sections } = await listSections(docType, language);
      if (docType !== this.docType || language !== this.language) return;
      // Somebody may be choosing in the dropdown: its entries stay.
      if (document.activeElement === this.select) return;
      this.given = sections;
      this.arrange();
    } catch (error) {
      console.error("[sections] not renewed", error);
    }
  }

  /** The sections as a paper has them; anew after a phone was turned, for the labels. */
  arrange(): void {
    this.sections = inPaperOrder(this.given);
    this.render();
  }

  private onPhone(): boolean {
    return window.matchMedia(MOBILE_BREAKPOINT).matches;
  }

  /** The phone's rows say the length at their end; its bar has no room for it. */
  private label(section: SectionEntry, index: number): string {
    if (this.onPhone()) return sectionLabel(section, this.original);
    const length = this.length(section);
    return `${index + 1}. ${sectionLabel(section, this.original)}${length ? ` · ${length}` : ""}`;
  }

  /** How many sections there are, and how long they are together. */
  together(): { sections: number; length: string } {
    const sum = { words: 0, characters: 0 };
    for (const { name, length } of this.sections) {
      if (!length || name === "authors") continue;
      sum.words += length.words;
      sum.characters += length.characters;
    }
    return {
      sections: this.sections.length,
      length: lengthText(sum, this.language || this.original),
    };
  }

  /** "1,234字"; the authors are no text to count. */
  private length({ name, path, length }: SectionEntry): string {
    if (!length || name === "authors") return "";
    return lengthText(length, languageOfPath(path) || this.original);
  }

  /** The text of the open section, as it is being written: its length goes along. */
  typed(text: string): void {
    const index = this.sections.findIndex((s) => s.path === this.active?.path);
    if (index < 0) return;
    const section = this.sections[index];
    section.length = lengthOf(text);
    const option = this.select.options[index + 1];
    if (option) option.textContent = this.label(section, index);
    const row = this.listContainer
      ?.querySelectorAll(".writer-section-item")
      [index]?.querySelector(".writer-section-length");
    if (row) row.textContent = this.length(section);
    this.select.title = this.hover(section);
  }

  /** What the mouse is told: what this is, and both numbers. */
  private hover(section?: SectionEntry): string {
    const name = controlsTranslate("section");
    return section?.length ? `${name}: ${bothLengths(section.length)}` : name;
  }

  private render(): void {
    this.select.innerHTML = "";
    if (this.sections.length) {
      const whole = document.createElement("option");
      whole.value = WHOLE;
      whole.textContent = this.wholeName();
      this.select.append(whole);
    }
    this.sections.forEach((section, index) => {
      const option = document.createElement("option");
      option.value = section.path;
      option.textContent = this.label(section, index);
      this.select.appendChild(option);
    });
    this.renderList();
    if (this.active) this.select.value = this.whole ? WHOLE : this.active.path;
    if (this.whole) this.tellWhole(false);
  }

  /** The mobile Files pane: one 44px row per section, same order, same labels. */
  private renderList(): void {
    if (!this.listContainer) return;
    this.listContainer.innerHTML = "";
    if (this.sections.length) this.listContainer.append(this.wholeItem());
    this.sections.forEach((section, index) => {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "writer-section-item";
      item.dataset.path = section.path;
      item.textContent = this.label(section, index);
      const length = document.createElement("small");
      length.className = "writer-section-length";
      length.textContent = this.length(section);
      if (section.length) item.title = bothLengths(section.length);
      item.append(length);
      const last = lastText(section);
      if (last) {
        const note = document.createElement("small");
        note.className = "writer-section-last";
        note.textContent = last;
        item.append(note);
      }
      item.addEventListener("click", () => this.chooseSection(section));
      this.listContainer?.appendChild(item);
    });
    this.syncListActive();
  }

  private syncListActive(): void {
    const open = this.sections.find((s) => s.path === this.active?.path);
    this.lastNote.textContent = open ? lastText(open) : "";
    this.select.title = this.hover(open);
    if (!this.listContainer) return;
    for (const item of Array.from(
      this.listContainer.querySelectorAll<HTMLElement>(".writer-section-item, .writer-section-whole"),
    )) {
      const active = item.dataset.path === (this.whole ? WHOLE : this.active?.path);
      item.classList.toggle("is-active", active);
      if (active) item.setAttribute("aria-current", "true");
      else item.removeAttribute("aria-current");
    }
  }

  private wholeName(): string {
    return controlsTranslate(this.docType === "manuscript" ? "full" : "wholeDocument");
  }

  private wholeItem(): HTMLElement {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "writer-section-whole";
    item.dataset.path = WHOLE;
    item.textContent = this.wholeName();
    const length = document.createElement("small");
    length.className = "writer-section-length";
    length.textContent = this.together().length;
    item.append(length);
    item.addEventListener("click", () => this.chooseWhole());
    return item;
  }

  /** The whole paper, as if its entry was chosen. */
  chooseWhole(): void {
    this.whole = true;
    this.select.value = WHOLE;
    this.syncListActive();
    this.tellWhole(true);
  }

  private tellWhole(chosenNow: boolean): void {
    const rows = inPaperOrder(this.given).map((section) => ({
      name: sectionLabel(section, this.original),
      length: this.length(section),
      open: () => this.chooseSection(section),
    }));
    this.options.onWhole?.({ title: this.wholeName(), rows }, chosenNow);
  }

  /** A section is chosen again. */
  private leaveWhole(): void {
    if (!this.whole) return;
    this.whole = false;
    this.options.onWhole?.(null, true);
  }

  private handleChange(): void {
    if (this.select.value === WHOLE) {
      this.chooseWhole();
      return;
    }
    const section = this.sections.find((s) => s.path === this.select.value);
    if (section) this.chooseSection(section);
  }

  /** The section of exactly this file: another document can have one of the same name. */
  at(path: string): SectionEntry | null {
    return this.sections.find((s) => s.path === path) ?? null;
  }

  /** Locate a loaded section by a file reference (exact path, or basename of
   * the path / filename). Returns null when no section matches — used by the
   * hints "jump to source" path, where a hint's ``location.file`` may be a bare
   * name rather than the full section path. */
  findByFile(file: string): SectionEntry | null {
    if (!file) return null;
    const base = file.split("/").pop() || file;
    // A line of another language's text is not a line of this one.
    const of = file.includes("/") ? languageOfPath(file) : this.language;
    if (of !== this.language)
      return this.sections.find((s) => s.path === file) ?? null;
    return (
      this.sections.find((s) => s.path === file) ||
      this.sections.find((s) => (s.path.split("/").pop() || s.path) === base) ||
      this.sections.find((s) => s.filename === base) ||
      null
    );
  }

  /** Reflect a section as active in the dropdown WITHOUT firing onSelect —
   * used after a programmatic load (the caller already loaded the file) so the
   * dropdown stays in sync without triggering a second load. */
  markActive(section: SectionEntry, keepWhole = false): void {
    this.active = section;
    if (!keepWhole) this.leaveWhole();
    this.select.value = this.whole ? WHOLE : section.path;
    this.syncListActive();
  }

  private chooseSection(section: SectionEntry): void {
    this.active = section;
    this.leaveWhole();
    this.select.value = section.path;
    this.syncListActive();
    this.onSelect(section);
  }
}

/** "Bob, 28 Dec 09:41": who changed the section last. */
function lastText({ last }: SectionEntry): string {
  if (!last) return "";
  const names = last.by.map(({ name, me, agent }) => {
    const who = me ? sinceText("you") : name || sinceText("somebody");
    return agent ? sinceText("agentOf", { name: who }) : who;
  });
  return [...names, dateText(last.at)].join(", ");
}

/** A text kept beside a section is marked: "Introduction (copy 2)". */
export function sectionLabel(section: SectionEntry, original = ""): string {
  const label = nameOf(section);
  // The author's own version of the original is no translation of it.
  const none = section.untranslated || section.only_comments;
  if (!none) return label;
  const says = original
    ? controlsTranslate("stillIn").replace("{language}", languageInWords(original))
    : controlsTranslate("untranslated");
  return `${label} (${says})`;
}

function nameOf(section: SectionEntry): string {
  const name = (raw: string) => sectionNameInPageLanguage(raw) ?? humanize(raw);
  if (!section.copy_of) return name(section.name);
  const copy = changedFileText("copyLabel", { n: String(section.copy_number) });
  return `${name(section.copy_of)} (${copy})`;
}

/** "01_introduction" → "Introduction"; "abstract" → "Abstract". */
export function humanize(raw: string): string {
  const stripped = raw.replace(/^\d+[_-]?/, "");
  return stripped
    .split(/[_-]/)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase())
    .join(" ");
}
