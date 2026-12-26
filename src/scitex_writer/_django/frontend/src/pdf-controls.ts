/**
 * PDF pane buttons: download, refresh, zoom, fit, PDF theme (split out of index.ts).
 */

import type { CompileController } from "./compile";
import { controlsTranslate } from "./controls-i18n";
import type { PDFViewer } from "./pdf-viewer";
import {
  cyclePdfThemeMode,
  getPdfThemeMode,
  pdfThemeIcon,
  pdfThemeLabel,
} from "./pdf-theme";

export interface PdfControlsOptions {
  pdf: PDFViewer | null;
  compile: CompileController | null;
  getCurrentPath: () => string | null;
}

export function wirePdfControls(
  root: HTMLElement,
  options: PdfControlsOptions,
): void {
  const { pdf, compile } = options;
  // Download PDF. The menu says which one it gives: a section is not the paper.
  root
    .querySelector<HTMLElement>("#btn-pdf-menu")
    ?.addEventListener("click", () => {
      const label = root.querySelector<HTMLElement>("#btn-pdf-download span");
      if (label)
        label.textContent = controlsTranslate(
          compile?.isSectionPreview ? "downloadSection" : "downloadWhole",
        );
    });
  root
    .querySelector<HTMLElement>("#btn-pdf-download")
    ?.addEventListener("click", () => {
      const paper =
        compile?.paperName ||
        root.querySelector<HTMLSelectElement>("#doc-type-select")?.value ||
        "manuscript";
      const a = document.createElement("a");
      if (!pdf?.downloadUrl) return;
      a.href = pdf.downloadUrl;
      a.download = compile?.isSectionPreview
        ? `${options.getCurrentPath()?.split("/").pop()?.replace(/\.tex$/, "") || "section"}-preview.pdf`
        : `${paper}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
    });

  root
    .querySelector<HTMLElement>("#btn-refresh-pdf")
    ?.addEventListener("click", async () => {
      await compile?.sectionChanged();
    });

  root
    .querySelector<HTMLElement>("#btn-pdf-zoom-in")
    ?.addEventListener("click", () => pdf?.setZoom(0.1));
  root
    .querySelector<HTMLElement>("#btn-pdf-zoom-out")
    ?.addEventListener("click", () => pdf?.setZoom(-0.1));
  root
    .querySelector<HTMLElement>("#btn-pdf-fit")
    ?.addEventListener("click", () => pdf?.setFitWidth());

  // PDF theme override (auto / light / dark) — separate from UI theme.
  const pdfThemeBtn = root.querySelector<HTMLElement>("#btn-pdf-theme");
  if (pdfThemeBtn) {
    const syncBtn = () => {
      const mode = getPdfThemeMode();
      const icon = pdfThemeBtn.querySelector<HTMLElement>("i");
      if (icon) icon.className = `fas ${pdfThemeIcon(mode)}`;
      pdfThemeBtn.setAttribute("title", `${pdfThemeLabel(mode)} (Alt+T)`);
    };
    syncBtn();
    pdfThemeBtn.addEventListener("click", () => {
      cyclePdfThemeMode();
      syncBtn();
    });
  }
}
