/**
 * Citations panel — rich scholar-aware cite browser.
 *
 * Two sub-tabs:
 *   • **In this manuscript** — entries from 00_shared/bib_files/*.bib,
 *     followed by papers saved to this project in Scholar that are not
 *     in the bibliography yet.
 *   • **Library** — all papers in the user's scholar library
 *
 * Interactions:
 *   • Click a card to insert `\cite{key}` at the editor cursor. A Scholar
 *     paper not yet in the bibliography is added to bibliography.bib first,
 *     so compile resolves the key.
 *   • Ctrl/Cmd-click toggles card selection (multi-select); clicking a
 *     selected card cites the whole selection.
 *   • Drag a card into Monaco to insert `\cite{key}` (joins selected
 *     keys with commas if the dragged card is part of the selection).
 *   • Click **Enrich** to resolve the bibliography's papers into the
 *     user's Scholar library (abstracts, DOIs, impact factors).
 *   • In the Library tab, **+** adds a paper to bibliography.bib without
 *     citing it.
 *
 * Port of scitex-cloud's `_citations-panel/` modules, condensed into
 * one file because this panel is the only consumer and splitting adds
 * no value for us.
 */
import {
  type BibEntry,
  bibEntries,
  scholarAddToManuscript,
  scholarEnrich,
  scholarLibrary,
  type ScholarLibraryEntry,
  scholarStatus,
  type ScholarStatus,
} from "./api";
import {
  escapeHtml,
  libraryCardHtml,
  manuscriptCardHtml,
} from "./citation-cards";
import { invalidateCitationCache } from "./cite-completion";
import { projectRefFromLocation } from "./presence";

const SEARCH = {
  en: { none: "No match.", search: "Search for a new paper" },
  ja: { none: "一致する文献がありません。", search: "新しい論文を検索" },
} as const;

/** Nothing matches: the way to Scholar, where the host has it. */
function noMatchHtml(term: string): string {
  const words = SEARCH[document.documentElement.lang.toLowerCase().startsWith("ja") ? "ja" : "en"];
  const project = projectRefFromLocation();
  const onHub = document.querySelector<HTMLElement>(".writer-app")?.dataset.appMode === "hub";
  if (!onHub || !project) return words.none;
  const query = new URLSearchParams({ project, q: term });
  return `${words.none}</p><p class="insert-panel-empty"><a class="btn btn-primary citations-search-new"
    href="${escapeHtml(`/apps/scholar/?${query}`)}" target="_blank" rel="noopener">${words.search}</a>`;
}

type CiteTab = "manuscript" | "library";

interface PanelOptions {
  container: HTMLElement;
  onSelectionChange?: (keys: string[]) => void;
  /** Insert text at the editor cursor (the host owns the editor). */
  insertAtCursor?: (snippet: string) => void;
}

export class CitationsPanel {
  private el: HTMLElement;
  private activeTab: CiteTab = "manuscript";
  private manuscriptEntries: BibEntry[] | null = null;
  private projectScholarEntries: ScholarLibraryEntry[] = [];
  private libraryEntries: ScholarLibraryEntry[] | null = null;
  private scholarState: ScholarStatus | null = null;
  private selected: Set<string> = new Set();
  private onSelectionChange: ((keys: string[]) => void) | undefined;
  private insertAtCursor: ((snippet: string) => void) | undefined;
  private searchTerm = "";

  constructor(opts: PanelOptions) {
    this.el = opts.container;
    this.onSelectionChange = opts.onSelectionChange;
    this.insertAtCursor = opts.insertAtCursor;
  }

  /** Re-attach to a freshly rendered container (the host rebuilt it). */
  attach(container: HTMLElement): void {
    this.el = container;
  }

  async render(): Promise<void> {
    // Fire scholar status lookup non-blocking; render shell immediately.
    this.el.innerHTML = this.shellHtml();
    this.wireTabs();
    this.wireSearch();
    this.wireEnrichButton();

    if (!this.scholarState) {
      this.scholarState = await scholarStatus().catch(() => null);
      this.updateEnrichHint();
    }
    await this.renderActiveTab();
  }

  getSelectedKeys(): string[] {
    return Array.from(this.selected);
  }

  clearSelection(): void {
    this.selected.clear();
    this.el
      .querySelectorAll(".citation-card.selected")
      .forEach((c) => c.classList.remove("selected"));
    this.notifySelectionChange();
  }

  private shellHtml(): string {
    return `
      <div class="citations-panel">
        <div class="citations-tabs">
          <button class="citations-tab active" data-tab="manuscript">In this manuscript</button>
          <button class="citations-tab" data-tab="library">Library</button>
        </div>
        <div class="citations-controls">
          <input class="citations-search" type="search"
                 placeholder="Filter by title / key / DOI…" />
          <button class="btn btn-primary btn-sm citations-enrich"
                  title="Enrich bibliography with scitex-scholar">
            <i class="fas fa-magic"></i><span>Enrich</span>
          </button>
        </div>
        <div class="citations-enrich-hint u-hidden"></div>
        <p class="citations-usage-hint" style="margin:0 10px;font-size:11px;opacity:.75">Click a reference to cite it at the cursor.</p>
        <div class="citations-list"><p class="insert-panel-empty">Loading…</p></div>
      </div>
    `;
  }

  private wireTabs(): void {
    this.el.querySelectorAll<HTMLElement>(".citations-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        const tab = btn.dataset.tab as CiteTab;
        if (tab === this.activeTab) return;
        this.activeTab = tab;
        this.el
          .querySelectorAll<HTMLElement>(".citations-tab")
          .forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
        void this.renderActiveTab();
      });
    });
  }

  private wireSearch(): void {
    const input = this.el.querySelector<HTMLInputElement>(".citations-search");
    if (!input) return;
    input.addEventListener("input", () => {
      this.searchTerm = input.value.trim().toLowerCase();
      this.redrawList();
    });
  }

  private wireEnrichButton(): void {
    const btn = this.el.querySelector<HTMLButtonElement>(".citations-enrich");
    if (!btn) return;
    btn.addEventListener("click", async () => {
      if (!this.scholarState?.scholar_cli_on_path) {
        this.showEnrichHint(
          this.scholarState?.hosted
            ? "Enrichment is not available on this server."
            : "scitex-scholar is not installed. Run <code>pip install scitex-scholar</code> (or <code>uv pip install 'scitex-writer[all]'</code>), then click again.",
        );
        return;
      }
      btn.disabled = true;
      btn.innerHTML = `<i class="fas fa-spinner fa-spin"></i> Enriching…`;
      try {
        const res = await scholarEnrich().catch(() => ({
          ok: false,
          log: "The server could not run enrichment. Try again later.",
        }));
        if (res.ok) {
          // Invalidate caches; re-fetch.
          this.manuscriptEntries = null;
          this.libraryEntries = null;
          invalidateCitationCache();
          await this.renderActiveTab();
          this.showEnrichHint("Enrichment finished.", "success");
        } else {
          this.showEnrichHint(
            `Enrichment failed. <details><summary>Log</summary><pre>${escapeHtml(res.log)}</pre></details>`,
            "error",
          );
        }
      } finally {
        btn.disabled = false;
        btn.innerHTML = `<i class="fas fa-magic"></i> Enrich`;
      }
    });
  }

  private updateEnrichHint(): void {
    if (!this.scholarState) return;
    if (!this.scholarState.scholar_cli_on_path && !this.scholarState.hosted) {
      this.showEnrichHint(
        "Optional: install <code>scitex-scholar</code> to enrich citations with abstracts, DOIs, impact factors, and OA links.",
        "info",
      );
    }
  }

  private showEnrichHint(
    html: string,
    kind: "info" | "success" | "error" = "info",
  ): void {
    const hint = this.el.querySelector<HTMLElement>(".citations-enrich-hint");
    if (!hint) return;
    hint.className = `citations-enrich-hint citations-enrich-hint--${kind}`;
    hint.innerHTML = html;
  }

  private async renderActiveTab(): Promise<void> {
    if (this.activeTab === "manuscript") {
      if (!this.manuscriptEntries) {
        try {
          const res = await bibEntries();
          this.manuscriptEntries = res.entries;
          this.projectScholarEntries = res.scholar_entries ?? [];
        } catch (err) {
          this.setListError(String(err));
          return;
        }
      }
    } else {
      if (!this.libraryEntries) {
        try {
          const res = await scholarLibrary(500, 0);
          this.libraryEntries = res.entries;
          if (res.reason === "no_library") {
            this.libraryEntries = [];
          }
        } catch (err) {
          this.setListError(String(err));
          return;
        }
      }
    }
    this.redrawList();
  }

  private redrawList(): void {
    const list = this.el.querySelector<HTMLElement>(".citations-list");
    if (!list) return;
    if (this.activeTab === "manuscript") {
      const entries = this.filteredManuscript();
      const saved = this.filterScholar(this.projectScholarEntries);
      if (entries.length === 0 && saved.length === 0) {
        list.innerHTML = `<p class="insert-panel-empty">${
          this.searchTerm
            ? noMatchHtml(this.searchTerm)
            : "No references yet. Save papers in Scholar with this project selected, and they appear here."
        }</p>`;
        return;
      }
      const savedHtml = saved.length
        ? `<div class="citations-group-title" style="margin-top:6px;font-size:11px;font-weight:600;opacity:.75">Saved in Scholar · click to cite</div>` +
          saved.map((e) => libraryCardHtml(e, "scholar")).join("")
        : "";
      list.innerHTML =
        entries
          .map((e) => manuscriptCardHtml(e, this.selected.has(e.citation_key))).join("") + savedHtml;
    } else {
      const entries = this.filteredLibrary();
      if (entries.length === 0) {
        list.innerHTML = `<p class="insert-panel-empty">${
          this.searchTerm
            ? noMatchHtml(this.searchTerm)
            : this.scholarState?.library_available
              ? "Your Scholar library is empty. Search in Scholar and press Save to add papers."
              : "No Scholar library yet. Search in Scholar and press Save to start one."
        }</p>`;
        return;
      }
      list.innerHTML = entries
        .map((e) => libraryCardHtml(e, "library"))
        .join("");
    }
    this.wireCardEvents(list);
  }

  private filteredManuscript(): BibEntry[] {
    const all = this.manuscriptEntries ?? [];
    if (!this.searchTerm) return all;
    const q = this.searchTerm;
    return all.filter(
      (e) =>
        e.citation_key.toLowerCase().includes(q) ||
        (e.title || "").toLowerCase().includes(q) ||
        (e.doi || "").toLowerCase().includes(q) ||
        (e.scholar?.title || "").toLowerCase().includes(q),
    );
  }

  private filteredLibrary(): ScholarLibraryEntry[] {
    return this.filterScholar(this.libraryEntries ?? []);
  }

  private filterScholar(all: ScholarLibraryEntry[]): ScholarLibraryEntry[] {
    if (!this.searchTerm) return all;
    const q = this.searchTerm;
    return all.filter(
      (e) =>
        (e.title || "").toLowerCase().includes(q) ||
        (e.doi || "").toLowerCase().includes(q) ||
        (e.paper_id || "").toLowerCase().includes(q),
    );
  }

  private wireCardEvents(list: HTMLElement): void {
    list.querySelectorAll<HTMLElement>(".citation-card").forEach((card) => {
      const kind = card.dataset.kind as "manuscript" | "library" | "scholar";
      if (kind === "manuscript") {
        card.addEventListener("click", (e) =>
          this.handleManuscriptClick(card, e as MouseEvent),
        );
        card.addEventListener("dragstart", (e) =>
          this.handleDragStart(card, e as DragEvent),
        );
        card.addEventListener("dragend", () =>
          card.classList.remove("dragging"),
        );
      } else {
        card.addEventListener("click", () => void this.handleScholarCite(card));
        const btn = card.querySelector<HTMLButtonElement>(".citation-add-btn");
        btn?.addEventListener("click", (e) => {
          e.stopPropagation();
          void this.handleLibraryAdd(card, btn);
        });
      }
    });
  }

  private handleManuscriptClick(card: HTMLElement, e: MouseEvent): void {
    const key = card.dataset.citationKey;
    if (!key) return;
    if (e.ctrlKey || e.metaKey) {
      if (this.selected.has(key)) {
        this.selected.delete(key);
        card.classList.remove("selected");
      } else {
        this.selected.add(key);
        card.classList.add("selected");
      }
      this.notifySelectionChange();
    } else {
      // Plain click cites: the whole selection when this card is part of a
      // multi-selection, otherwise just this card.
      const keys =
        this.selected.has(key) && this.selected.size > 1
          ? Array.from(this.selected)
          : [key];
      this.cite(keys);
    }
  }

  /** Insert `\cite{keys}` at the editor cursor and confirm in the panel. */
  private cite(keys: string[]): void {
    const snippet = `\\cite{${keys.join(",")}}`;
    if (!this.insertAtCursor) {
      this.showEnrichHint("Drag the reference into the editor to cite it.");
      return;
    }
    this.insertAtCursor(snippet);
    this.clearSelection();
    this.showEnrichHint(
      `Inserted <code>${escapeHtml(snippet)}</code> at the cursor.`,
      "success",
    );
  }

  /** Cite a Scholar paper: add its entry to bibliography.bib, then insert. */
  private async handleScholarCite(card: HTMLElement): Promise<void> {
    const paperId = card.dataset.paperId;
    if (!paperId || card.dataset.busy) return;
    card.dataset.busy = "1";
    card.style.opacity = "0.6";
    try {
      const res = await scholarAddToManuscript(paperId).catch(() => null);
      if (!res?.ok || !res.citation_key) {
        this.showEnrichHint(
          "Could not add this paper to the bibliography. Try again.",
          "error",
        );
        return;
      }
      this.cite([res.citation_key]);
      // The paper now lives in the bibliography: refresh the list.
      this.manuscriptEntries = null;
      invalidateCitationCache();
      if (this.activeTab === "manuscript") await this.renderActiveTab();
    } finally {
      delete card.dataset.busy;
      card.style.opacity = "";
    }
  }

  private handleDragStart(card: HTMLElement, e: DragEvent): void {
    const key = card.dataset.citationKey;
    if (!key || !e.dataTransfer) return;
    const payload =
      this.selected.has(key) && this.selected.size > 1
        ? `\\cite{${Array.from(this.selected).join(",")}}`
        : `\\cite{${key}}`;
    // Custom MIME lets Monaco-drop filter by source; text/plain kept as a
    // fallback so dropping into other text fields still works.
    e.dataTransfer.setData("application/x-scitex-cite", payload);
    e.dataTransfer.setData("text/plain", payload);
    e.dataTransfer.effectAllowed = "copy";
    card.classList.add("dragging");
  }

  private async handleLibraryAdd(
    card: HTMLElement,
    btn: HTMLButtonElement,
  ): Promise<void> {
    const paperId = card.dataset.paperId;
    if (!paperId) return;
    const original = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<i class="fas fa-spinner fa-spin"></i>`;
    try {
      const res = await scholarAddToManuscript(paperId).catch(() => null);
      if (res?.ok) {
        btn.innerHTML = `<i class="fas fa-check"></i>`;
        this.manuscriptEntries = null;
        invalidateCitationCache();
      } else {
        btn.innerHTML = `<i class="fas fa-exclamation-triangle"></i>`;
        this.showEnrichHint(
          "Could not add this paper to the bibliography. Try again.",
          "error",
        );
      }
    } finally {
      setTimeout(() => {
        btn.disabled = false;
        btn.innerHTML = original;
      }, 1500);
    }
  }

  private setListError(msg: string): void {
    const list = this.el.querySelector<HTMLElement>(".citations-list");
    if (list)
      list.innerHTML = `<p class="insert-panel-error">${escapeHtml(msg)}</p>`;
  }

  private notifySelectionChange(): void {
    this.onSelectionChange?.(Array.from(this.selected));
  }
}
