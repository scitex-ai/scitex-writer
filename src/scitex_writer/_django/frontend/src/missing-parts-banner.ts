/**
 * A line above the text when this server lacks something the paper needs for
 * its PDF. The server decides (`_core/_system_check.py`); nothing is shown for
 * parts the paper does not use.
 */

import type { MissingPart } from "./api";
import { isJapanese } from "./compile-diagnostics-i18n";

const LANGUAGES_JA: Record<string, string> = {
  ja: "日本語", "zh-hans": "中国語", "zh-hant": "中国語", ko: "韓国語",
};

export function missingPartText(part: MissingPart): string {
  if (!isJapanese()) return part.message;
  if (part.key === "pdf")
    return "このサーバーにはLaTeXが入っていないため、PDFを作れません。文章はそのまま書けて、保存されます。";
  const language = LANGUAGES_JA[part.language] ?? "日本語など";
  return (
    `このサーバーには${language}の文字を印刷する部品が入っていないため、` +
    "この論文のPDFを作れません。文章はそのまま書けて、保存されます。"
  );
}

/** Puts the line before `before`; nothing when nothing is missing. */
export function showMissingParts(before: HTMLElement, parts: MissingPart[] | undefined): void {
  for (const part of parts ?? []) {
    const line = document.createElement("div");
    line.className = 
      "stx-app-file-saving__line stx-app-file-saving__line--choice missing-part-line";
    line.setAttribute("role", "status");
    line.dataset.part = part.key;
    const words = document.createElement("p");
    words.className = "stx-app-file-saving__words";
    words.textContent = missingPartText(part);
    line.append(words);
    before.before(line);
  }
}
