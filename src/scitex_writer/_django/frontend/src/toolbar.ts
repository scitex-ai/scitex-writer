/**
 * Writer toolbar — doc-type picker, font-size, dark-mode, word count.
 * Mirrors the look of scitex.ai/apps/writer top bar.
 */

import type { SectionEntry } from "./api";
import { controlsTranslate } from "./controls-i18n";
import type { UiTheme } from "./host-theme-fallback";
import { sectionLabel } from "./sections";
import {
  applyUiTheme,
  syncWriterThemeButton,
} from "./host-theme-fallback";

type DocTypeHandler = (docType: string) => void;
type FontSizeHandler = (size: number) => void;
type ThemeHandler = (mode: UiTheme) => void;

export interface ToolbarHandles {
  setWordCount: (count: number) => void;
  setSavedStatus: (
    status: "saved" | "saving" | "error" | "changed" | "unsaved" | "",
  ) => void;
}

export function mountToolbar(
  root: HTMLElement,
  callbacks: {
    onDocType: DocTypeHandler;
    onFontSize: FontSizeHandler;
    onTheme: ThemeHandler;
  },
): ToolbarHandles {
  const docSelect = root.querySelector<HTMLSelectElement>("#doc-type-select");
  docSelect?.addEventListener("change", () =>
    callbacks.onDocType(docSelect.value),
  );

  const fontSizeEl = root.querySelector<HTMLSelectElement>("#font-size-select");
  fontSizeEl?.addEventListener("change", () =>
    callbacks.onFontSize(Number.parseInt(fontSizeEl.value, 10)),
  );

  const themeBtn = root.querySelector<HTMLButtonElement>("#btn-toggle-theme");
  // State sync lives in host-theme-fallback so the host row and this button
  // never disagree about the rendered theme.
  syncWriterThemeButton();
  themeBtn?.addEventListener("click", () => {
    // Route through the shared applier: attribute + canonical storage keys
    // ("stx-theme" — the key the pre-paint boot and the host honour) +
    // theme-changed event. The previous "scitex-theme" key was write-only:
    // nothing ever read it back, so the choice died on reload.
    const next =
      document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    applyUiTheme(next);
    callbacks.onTheme(next);
  });

  const more = root.querySelector<HTMLDetailsElement>(".writer-toolbar-overflow");
  if (more) closeLikeAMenu(more);

  const saved = root.querySelector<HTMLElement>("#save-status");
  const wordCount = root.querySelector<HTMLElement>("#word-count");

  return {
    setWordCount(count: number) {
      if (wordCount) wordCount.textContent = `${count} words`;
    },
    setSavedStatus(status) {
      if (!saved) return;
      saved.className = "save-status";
      if (status === "saved") {
        saved.textContent = "Saved";
        saved.classList.add("saved");
      } else if (status === "saving") {
        saved.textContent = "Saving…";
        saved.classList.add("saving");
      } else if (status === "error") {
        saved.textContent = "Save failed";
        saved.classList.add("error");
      } else if (status === "changed" || status === "unsaved") {
        saved.textContent = controlsTranslate("notSaved");
        saved.classList.add("error");
      } else {
        saved.textContent = "";
      }
    },
  };
}

export function countWords(text: string): number {
  // Strip LaTeX commands + comments before counting
  const plain = text
    .replace(/%.*$/gm, "")
    .replace(/\\[a-zA-Z]+\*?(\[[^\]]*\])?(\{[^}]*\})?/g, " ")
    .replace(/[{}]/g, " ");
  const matches = plain.trim().match(/\S+/g);
  return matches ? matches.length : 0;
}

/* Operator 2026-10-23: the Draft option names the open section
 * (e.g. "Abstract") and Full names the document (e.g. "Manuscript")
 * instead of the generic static labels. Runs on every section load,
 * so tab switches, hint jumps and doc-type reloads all stay current. */
export function updateCompileModeLabels(
root: HTMLElement | null,
section: SectionEntry,
): void {
  const modeSelect = root?.querySelector<HTMLSelectElement>(
    "#compile-mode-select",
  );
  const docLabel =
    root
      ?.querySelector<HTMLSelectElement>("#doc-type-select")
      ?.selectedOptions[0]?.textContent?.trim() || "Manuscript";
  const preview = modeSelect?.querySelector<HTMLOptionElement>(
    'option[value="preview"]',
  );
  const full = modeSelect?.querySelector<HTMLOptionElement>(
    'option[value="full"]',
  );
  if (preview) preview.textContent = sectionLabel(section);
  if (full) full.textContent = docLabel;
}

/** A click outside or Escape closes an open <details>, as for any menu. */
function closeLikeAMenu(menu: HTMLDetailsElement): void {
  document.addEventListener("click", (event) => {
    if (menu.open && !menu.contains(event.target as Node)) menu.open = false;
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !menu.open) return;
    menu.open = false;
    menu.querySelector("summary")?.focus();
  });
}
