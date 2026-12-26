/**
 * Section dropdown — render the doc-type's .tex sections as a <select>,
 * matching the scitex.ai/apps/writer layout: two adjacent dropdowns, one
 * for doc type, one for section. Selecting loads the file into the editor.
 */

import type { SectionEntry } from "./api";
import { listSections } from "./api";
import { controlsTranslate } from "./controls-i18n";
import { sectionNameInPageLanguage } from "./front-matter-i18n";
import { languageOfPath, originalPath } from "./paper-language";

type SectionSelectHandler = (section: SectionEntry) => void;

export interface SectionTabsOptions {
  /**
   * Second render target for the SAME sections — writer's mobile Files pane
   * (`#writer-mobile-section-list`), where a vertical list of 44px rows beats a
   * dropdown. It renders from this instance's one fetch and shares its active
   * state, so the phone list cannot drift from the desktop dropdown.
   */
  listContainer?: HTMLElement;
}

export class SectionTabs {
  private container: HTMLElement;
  private onSelect: SectionSelectHandler;
  private select: HTMLSelectElement;
  private listContainer: HTMLElement | null;
  private active: SectionEntry | null = null;
  private sections: SectionEntry[] = [];
  /** The language whose texts are listed; "" for the original. */
  language = "";

  constructor(
    container: HTMLElement,
    onSelect: SectionSelectHandler,
    options: SectionTabsOptions = {},
  ) {
    this.container = container;
    this.onSelect = onSelect;
    this.listContainer = options.listContainer ?? null;

    this.select = document.createElement("select");
    this.select.className = "writer-select writer-section-select";
    this.select.title = controlsTranslate("section");
    this.select.setAttribute("aria-label", controlsTranslate("section"));
    this.select.addEventListener("change", () => this.handleChange());
    this.container.innerHTML = "";
    this.container.appendChild(this.select);
  }

  /** List the sections and open the first. False when there is none. */
  async load(docType: string): Promise<boolean> {
    await this.refresh(docType);
    if (this.sections.length > 0) this.chooseSection(this.sections[0]);
    return this.sections.length > 0;
  }

  /** The section `path` in the language listed now, if there is one. */
  sameSection(path: string): SectionEntry | null {
    const original = originalPath(path);
    return this.sections.find((s) => originalPath(s.path) === original) ?? null;
  }

  /** List the sections anew; the open one stays open. */
  async refresh(docType: string): Promise<void> {
    try {
      const response = await listSections(docType, this.language);
      this.sections = response.sections;
    } catch (err) {
      console.error("[sections] failed to load", err);
      this.sections = [];
    }
    this.render();
  }

  private render(): void {
    this.select.innerHTML = "";
    this.sections.forEach((section, index) => {
      const option = document.createElement("option");
      option.value = section.path;
      option.textContent = `${index + 1}. ${sectionLabel(section)}`;
      this.select.appendChild(option);
    });
    this.renderList();
    if (this.active) {
      this.select.value = this.active.path;
    }
  }

  /** The mobile Files pane: one 44px row per section, same order, same labels. */
  private renderList(): void {
    if (!this.listContainer) return;
    this.listContainer.innerHTML = "";
    this.sections.forEach((section, index) => {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "writer-section-item";
      item.dataset.path = section.path;
      item.textContent = `${index + 1}. ${sectionLabel(section)}`;
      item.addEventListener("click", () => this.chooseSection(section));
      this.listContainer?.appendChild(item);
    });
    this.syncListActive();
  }

  private syncListActive(): void {
    if (!this.listContainer) return;
    for (const item of Array.from(
      this.listContainer.querySelectorAll<HTMLElement>(".writer-section-item"),
    )) {
      const active = item.dataset.path === this.active?.path;
      item.classList.toggle("is-active", active);
      if (active) item.setAttribute("aria-current", "true");
      else item.removeAttribute("aria-current");
    }
  }

  private handleChange(): void {
    const section = this.sections.find((s) => s.path === this.select.value);
    if (section) this.chooseSection(section);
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
  markActive(section: SectionEntry): void {
    this.active = section;
    this.select.value = section.path;
    this.syncListActive();
  }

  private chooseSection(section: SectionEntry): void {
    this.active = section;
    this.select.value = section.path;
    this.syncListActive();
    this.onSelect(section);
  }
}

/** A text kept beside a section is marked: "Introduction (copy 2)". */
export function sectionLabel(section: SectionEntry): string {
  const name = (raw: string) => sectionNameInPageLanguage(raw) ?? humanize(raw);
  if (section.untranslated)
    return `${sectionLabel({ ...section, untranslated: false })} (${controlsTranslate("untranslated")})`;
  if (!section.copy_of) return name(section.name);
  const copy = controlsTranslate("copyLabel").replace(
    "{n}",
    String(section.copy_number),
  );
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
