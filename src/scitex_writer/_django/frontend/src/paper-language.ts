/**
 * The language of the text in the editor, chosen beside the section list.
 * Shown only for a paper whose config.yaml names another language.
 */
import type { PaperLanguages } from "./api";
import { controlsTranslate } from "./controls-i18n";

const IN_LANGUAGE = /^languages\/([^/]+)\/(.+)$/;

/** The original's path of a text: the same section in every language. */
export function originalPath(path: string): string {
  return IN_LANGUAGE.exec(path)?.[2] ?? path;
}

/** The language a path belongs to; "" for the original. */
export function languageOfPath(path: string): string {
  return IN_LANGUAGE.exec(path)?.[1] ?? "";
}

/** "ja" → "日本語": every language by its own name. */
export function languageName(code: string): string {
  try {
    const name = new Intl.DisplayNames([code], { type: "language" }).of(code) ?? code;
    return name.charAt(0).toLocaleUpperCase(code) + name.slice(1);
  } catch {
    return code;
  }
}

export class PaperLanguage {
  /** The chosen language; "" for the original. */
  current = "";
  private select: HTMLSelectElement;

  constructor(
    before: HTMLElement,
    languages: PaperLanguages,
    private storageKey: string,
    /** False when the page stayed where it was: the choice goes back. */
    private onChoose: (language: string) => Promise<boolean>,
  ) {
    this.select = document.createElement("select");
    this.select.id = "paper-language-select";
    this.select.className = "writer-select";
    this.select.title = controlsTranslate("paperLanguage");
    this.select.setAttribute("aria-label", this.select.title);
    for (const code of [languages.original, ...languages.others]) {
      const option = document.createElement("option");
      option.value = code === languages.original ? "" : code;
      option.textContent = languageName(code);
      option.lang = code;
      this.select.appendChild(option);
    }
    this.select.hidden = languages.others.length === 0;
    const kept = this.kept();
    if (languages.others.includes(kept)) this.show(kept);
    this.select.addEventListener("change", () => void this.choose(this.select.value));
    before.before(this.select);
  }

  /** True when the page shows `language` now. */
  async choose(language: string): Promise<boolean> {
    const earlier = this.current;
    if (language === earlier) return true;
    this.show(language);
    if (!(await this.onChoose(language))) {
      this.show(earlier);
      return false;
    }
    try {
      localStorage.setItem(this.storageKey, language);
    } catch {
      // Not kept: the page opens with the original next time.
    }
    return true;
  }

  private show(language: string): void {
    this.current = language;
    this.select.value = language;
  }

  private kept(): string {
    try {
      return localStorage.getItem(this.storageKey) ?? "";
    } catch {
      return "";
    }
  }
}
