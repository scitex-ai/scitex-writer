/**
 * The language of the text in the editor: that of the page, so nobody has to
 * choose. Another one is chosen in the menu, for this visit; the choice is
 * there only for a paper whose config.yaml names another language.
 */
import type { PaperLanguages } from "./api";
import { controlsTranslate } from "./controls-i18n";
import { authorsOf, paperLanguageText, plainCode } from "./paper-language-i18n";

const IN_LANGUAGE = /^languages\/([^/]+)\/(.+)$/;

/** The original's path of a text: the same section in every language. */
export function originalPath(path: string): string {
  return IN_LANGUAGE.exec(path)?.[2] ?? path;
}

/** The language a path belongs to; "" for the original. */
export function languageOfPath(path: string): string {
  return IN_LANGUAGE.exec(path)?.[1] ?? "";
}

/** Japanese and Chinese have no spaces between words: their characters count. */
export function countsCharacters(language: string): boolean {
  return /^(ja|zh)(-|$)/.test(language);
}

/** What the address asks for: `?section=methods&document=manuscript&text_lang=ja`. */
export function askedByAddress(search: string): {
  section: string;
  document: string;
  language: string;
} {
  const query = new URLSearchParams(search);
  // Not "lang": a host may take that for the language of the whole page.
  return {
    section: query.get("section") ?? "",
    document: query.get("document") ?? "",
    language: query.get("text_lang") ?? "",
  };
}

/** `href` with what `askedByAddress` reads from it. */
export function withPlace(
  href: string,
  place: { section: string; document: string; language: string },
): string {
  const url = new URL(href);
  url.searchParams.set("section", place.section);
  url.searchParams.set("document", place.document);
  if (place.language) url.searchParams.set("text_lang", place.language);
  return url.href;
}

/** "ja" → "日本語": every language by its own name. */
export function languageName(code: string): string {
  const plain = plainCode(code);
  try {
    const name = new Intl.DisplayNames([plain], { type: "language" }).of(plain) ?? plain;
    return name.charAt(0).toLocaleUpperCase(plain) + name.slice(1);
  } catch {
    return plain;
  }
}

export class PaperLanguage {
  /** The chosen language; "" for the original. */
  current = "";

  constructor(
    private select: HTMLSelectElement,
    languages: PaperLanguages,
    /** False when the page stayed where it was: the choice goes back. */
    private onChoose: (language: string) => Promise<boolean>,
  ) {
    this.select.title = controlsTranslate("paperLanguage");
    this.select.setAttribute("aria-label", this.select.title);
    const { original, others, original_is_kept: kept } = languages;
    for (const code of kept ? [...others, original] : [original, ...others]) {
      const option = document.createElement("option");
      option.value = code === languages.original ? "" : code;
      const isSource = kept && code === original;
      option.textContent = isSource ? paperLanguageText("source") : languageName(code);
      option.lang = code;
      this.select.appendChild(option);
    }
    this.select.hidden = languages.others.length === 0;
    const first = document.documentElement.lang.split("-")[0];
    if (others.includes(first)) this.show(first);
    // Where the person writes, not the original that is only shown.
    else if (kept) this.show(authorsOf(original));
    this.select.addEventListener("change", () => void this.choose(this.select.value));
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
    return true;
  }

  /** Shown for this visit, for example by an address. */
  show(language: string): void {
    this.current = language;
    this.select.value = language;
  }
}
