/**
 * The details column: hints, the record of compiling, this paper, shortcuts.
 * Everything in it is open, and the number of hints stands on the button that
 * leads here (`[data-hints-count]`), before anybody presses it. "Import /
 * Export" is there only while import-export.ts lists an entry.
 */

import { PROJECT_DIR, manuscriptHints } from "./api";
import type { Hint, HintsFeed } from "./api";
import { jumpOrSay, type JumpToLocation } from "./compile-diagnostics";
import { controlsTranslate } from "./controls-i18n";
import { detailsText as t, type DetailsWord } from "./details-i18n";
import { importExportEntries, renderImportExport } from "./import-export";
import { reportButton } from "./report-problem";
import { reportText } from "./report-problem-i18n";

type CardId = "hints" | "record" | "paper" | "import-export" | "help" | "shortcuts";
type Mode = "preview" | "full";

/** What is known of the paper, for people. */
export interface PaperFacts {
  name: string;
  sections: number;
  length: string;
  figures: number;
  tables: number;
}

export interface DetailsPanelOptions {
  /** Jump the editor to a source file and line. Without it a hint's place is plain text. */
  onJumpToLocation?: JumpToLocation;
  /** Jump the PDF viewer to a page (1-based). */
  onJumpToPage?: (page: number) => void;
  /** Open the record of the last compile. */
  onOpenRecord?: () => void;
  /** Asked each time the column is shown. */
  paperFacts?: () => Promise<PaperFacts>;
  /** Open the dialog that brings in a finished paper. */
  onImportPaper?: () => void;
}

const HINTS_SHOWN = 50;

const STATES: Record<string, { word: DetailsWord; color: string }> = {
  idle: { word: "idle", color: "#888" },
  compiling: { word: "compiling", color: "var(--warning, #d97706)" },
  ok: { word: "ok", color: "var(--success, #16a34a)" },
  warning: { word: "okWarning", color: "var(--warning, #d97706)" },
  error: { word: "failed", color: "var(--danger, #dc2626)" },
};

const SEVERITIES = {
  error: "var(--danger, #dc2626)",
  warning: "var(--warning, #d97706)",
  advice: "var(--info, #2563eb)",
  info: "#888",
} as const;
type Severity = keyof typeof SEVERITIES;

const SHORTCUTS: [string[], DetailsWord][] = [
  [["Ctrl", "S"], "save"],
  [["Ctrl", "Shift", "B"], "compile"],
  [["Esc"], "close"],
  [["Ctrl", "="], "zoomIn"],
  [["Ctrl", "-"], "zoomOut"],
  [["Ctrl", "0"], "fit"],
  [["Ctrl", "Shift", "R"], "refresh"],
  [["Alt", "T"], "theme"],
  [["Alt", "D"], "download"],
];

export class DetailsPanel {
  private facts: PaperFacts | null = null;
  private hints: HintsFeed | null = null;
  private readonly states: Record<Mode, { status: string; at: string }> = {
    preview: { status: "idle", at: "" },
    full: { status: "idle", at: "" },
  };

  constructor(
    private readonly container: HTMLElement,
    private readonly options: DetailsPanelOptions = {},
  ) {
    this.render();
    if (PROJECT_DIR) void this.refreshHints();
  }

  setCompileStatus(mode: Mode, status: string): void {
    const done = status !== "idle" && status !== "compiling";
    const at = done
      ? new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false })
      : "";
    this.states[mode] = { status, at };
    this.render();
  }

  /** Read the hints anew: a compile writes them. */
  async refreshHints(): Promise<void> {
    try {
      this.hints = await manuscriptHints();
    } catch (err) {
      console.warn("[details] hints fetch failed", err);
      this.hints = null;
    }
    this.showCount();
    this.render();
  }

  /** The column is on the screen: what it says of the paper is asked now. */
  async shown(): Promise<void> {
    if (!PROJECT_DIR) return;
    void this.refreshHints();
    try {
      this.facts = (await this.options.paperFacts?.()) ?? null;
      this.render();
    } catch (err) {
      console.warn("[details] the paper's facts did not come", err);
    }
  }

  openSection(id: CardId): void {
    this.container
      .querySelector<HTMLElement>(`[data-id="${id}"]`)
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  private showCount(): void {
    for (const badge of document.querySelectorAll<HTMLElement>("[data-hints-count]")) {
      badge.hidden = !this.hints;
      badge.textContent = String(this.hints?.summary.total ?? "");
      badge.title = t("hints");
    }
  }

  private render(): void {
    const card = (id: CardId, title: string, body: string) => `
      <section class="details-card" data-id="${id}">
        <h3 class="details-title">${title}</h3>${body}
      </section>`;
    const count = this.hints
      ? ` <span class="details-count">${this.hints.summary.total}</span>`
      : "";
    this.container.innerHTML = [
      card("hints", t("hints") + count, this.hintsBody()),
      card("paper", t("paper"), this.paperBody()),
      card("record", t("record"), this.recordBody()),
      importExportEntries.length
        ? card(
            "import-export",
            controlsTranslate("importExport"),
            renderImportExport(importExportEntries),
          )
        : "",
      card("help", reportText("help"), ""),
      card("shortcuts", t("shortcuts"), shortcutsBody()),
    ].join("");
    this.wire();
  }

  private recordBody(): string {
    const rows = (["preview", "full"] as const).map((mode) => {
      const { status, at } = this.states[mode];
      const { word, color } = STATES[status] ?? STATES.idle;
      return row(t(mode), `${dot(color)}${t(word)}${at ? ` · ${at}` : ""}`);
    });
    const open = this.options.onOpenRecord
      ? `<button type="button" class="btn btn-sm details-open-record">${t("openRecord")}</button>`
      : "";
    return rows.join("") + open;
  }

  private paperBody(): string {
    if (!PROJECT_DIR) return hint(t("noPaper"));
    const { facts } = this;
    if (!facts) return "";
    return [
      row(t("name"), escapeHtml(facts.name)),
      row(t("sections"), String(facts.sections)),
      row(t("length"), escapeHtml(facts.length)),
      row(t("figures"), String(facts.figures)),
      row(t("tables"), String(facts.tables)),
    ].join("");
  }

  private hintsBody(): string {
    const feed = this.hints;
    if (!feed) return hint(t("notLooked"));
    if (feed.summary.total === 0) return hint(t("noHints"));
    const kinds = (Object.keys(SEVERITIES) as Severity[])
      .filter((severity) => feed.summary.by_severity[severity])
      .map((severity) => `${t(severity)} ${feed.summary.by_severity[severity]}`)
      .join(" · ");
    const rows = feed.hints
      .slice(0, HINTS_SHOWN)
      .map((one) =>
        row(
          `${dot(SEVERITIES[one.severity as Severity] ?? SEVERITIES.info)}${escapeHtml(one.message)}`,
          this.place(one),
        ),
      )
      .join("");
    const more = feed.hints.length - HINTS_SHOWN;
    return hint(kinds) + rows + (more > 0 ? hint(t("more", more)) : "");
  }

  /** Where a hint points: a link when this page can go there. */
  private place({ location }: Hint): string {
    if (!location) return "";
    const { file, line, page } = location;
    const parts: string[] = [];
    const link = (data: string, words: string) =>
      `<a href="#" class="details-hint-jump" ${data} title="${t("goThere")}">${words}</a>`;
    const plain = (words: string) => `<span class="details-mono">${words}</span>`;
    if (file && line != null) {
      const words = `${escapeHtml(file)}:${line}`;
      parts.push(
        this.options.onJumpToLocation
          ? link(`data-jump-file="${escapeHtml(file)}" data-jump-line="${line}"`, words)
          : plain(words),
      );
    } else if (file) parts.push(plain(escapeHtml(file)));
    else if (line != null) parts.push(plain(t("line", line)));
    if (page != null) {
      const words = t("page", page);
      parts.push(this.options.onJumpToPage ? link(`data-jump-page="${page}"`, words) : plain(words));
    }
    return parts.join(" ");
  }

  private wire(): void {
    this.container
      .querySelector("[data-import-paper]")
      ?.addEventListener("click", () => this.options.onImportPaper?.());
    this.container.querySelector('[data-id="help"]')?.append(reportButton());
    this.container
      .querySelector(".details-open-record")
      ?.addEventListener("click", () => this.options.onOpenRecord?.());
    for (const link of this.container.querySelectorAll<HTMLElement>(".details-hint-jump")) {
      link.addEventListener("click", (event) => {
        event.preventDefault();
        const { jumpPage, jumpFile, jumpLine } = link.dataset;
        if (jumpPage != null) this.options.onJumpToPage?.(Number(jumpPage));
        else if (jumpFile && jumpLine != null && this.options.onJumpToLocation)
          void jumpOrSay(link, this.options.onJumpToLocation, jumpFile, Number(jumpLine));
      });
    }
  }
}

function shortcutsBody(): string {
  return SHORTCUTS.map(([keys, word]) =>
    row(t(word), keys.map((key) => `<kbd>${key}</kbd>`).join("+")),
  ).join("");
}

const row = (left: string, right: string): string =>
  `<div class="details-row"><span>${left}</span><span class="details-value">${right}</span></div>`;
const hint = (words: string): string => `<p class="details-hint">${words}</p>`;
const dot = (color: string): string =>
  `<span class="details-dot" style="background:${color}"></span> `;

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
