/**
 * Writer toolbar — doc-type picker, font-size, dark-mode, state of the text.
 * Mirrors the look of scitex.ai/apps/writer top bar.
 */

import { changedFileText } from "./changed-file-i18n";
import type { UiTheme } from "./host-theme-fallback";
import { isMobileViewport } from "./mobile";
import { phoneText } from "./phone-i18n";
import { showWithIcon, type IconName } from "./phone-icons";
import {
  applyUiTheme,
  syncWriterThemeButton,
} from "./host-theme-fallback";

type DocTypeHandler = (docType: string) => void;
type FontSizeHandler = (size: number) => void;
type ThemeHandler = (mode: UiTheme) => void;

export interface ToolbarHandles {
  setSavedStatus: (
    status: "saved" | "saving" | "error" | "changed" | "",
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

  const saved = root.querySelector<HTMLElement>("#save-status");

  return {
    setSavedStatus(status) {
      if (!saved) return;
      const phone = isMobileViewport();
      const show = (kind: string, name: IconName, word: string): void => {
        saved.className = `save-status ${kind}`;
        if (phone) showWithIcon(saved, name, word);
        else saved.textContent = word;
      };
      if (status === "saved") show("saved", "saved", phoneText("saved"));
      else if (status === "saving") show("saving", "saving", phoneText("saving"));
      else if (status === "error") show("error", "error", phoneText("error"));
      else if (status === "changed") show("error", "notSaved", changedFileText("notSaved"));
      else {
        saved.className = "save-status";
        saved.textContent = "";
      }
    },
  };
}

