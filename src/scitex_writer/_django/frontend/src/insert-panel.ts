/**
 * Icon-bar insert panel — Cite / Fig / Table / History tabs between the
 * Monaco editor and the PDF preview. Drag an entry into Monaco or use its
 * explicit Insert reference action; clicking its thumbnail never edits text.
 */

import {
  addProjectFigure,
  listFigures,
  listProjectFigures,
  listTables,
  resourceUrl,
} from "./api";
import type { MediaEntry, ProjectFigure } from "./api";
import { CitationsPanel } from "./citations-panel";
import { controlsTranslate } from "./controls-i18n";
import {
  projectRefFromLocation,
  startPresence,
  stopPresence,
} from "./presence";

export type InsertPaneId =
  | "pdf"
  | "cite"
  | "fig"
  | "table"
  | "collab"
  | "history";

export const INSERT_MIME = "application/x-scitex-insert";
export const CITE_MIME = "application/x-scitex-cite"; // legacy, kept reading

interface PanelOptions {
  bar: HTMLElement;
  panel: HTMLElement;
  getDocType: () => string;
  insertAtCursor: (snippet: string) => void;
  /** Operator 2026-10-23: the rail switches the large preview pane
   * instead of expanding beside it. When set, rail clicks delegate to
   * the host switcher; otherwise the legacy expand/collapse runs. */
  onSelect?: (pane: InsertPaneId) => void;
}

export class InsertPanel {
  private opts: PanelOptions;
  private active: InsertPaneId | null = null;
  private citationsPanel: CitationsPanel | null = null;
  private figCache: Record<string, MediaEntry[]> = {};
  private projectFigCache: Record<string, ProjectFigure[]> = {};
  private tableCache: Record<string, MediaEntry[]> = {};

  constructor(opts: PanelOptions) {
    this.opts = opts;
    this.wireBar();
    this.close();
  }

  private wireBar(): void {
    this.opts.bar
      .querySelectorAll<HTMLElement>("[data-pane]")
      .forEach((btn) => {
        btn.addEventListener("click", () => {
          const pane = btn.dataset.pane as InsertPaneId;
          if (this.opts.onSelect) {
            this.opts.onSelect(pane);
            return;
          }
          if (this.active === pane) this.close();
          else this.open(pane);
        });
      });
  }

  close(): void {
    this.active = null;
    stopPresence();
    this.opts.panel.classList.add("u-hidden");
    this.opts.bar
      .querySelectorAll<HTMLElement>("[data-pane]")
      .forEach((b) => b.classList.remove("active"));
  }

  open(pane: InsertPaneId): void {
    this.active = pane;
    stopPresence();
    this.opts.panel.classList.remove("u-hidden");
    this.opts.bar
      .querySelectorAll<HTMLElement>("[data-pane]")
      .forEach((b) => b.classList.toggle("active", b.dataset.pane === pane));
    switch (pane) {
      case "pdf":
        // The PDF lives in #pdf-view, not the insert panel — the rail
        // just switches the large pane; nothing to render here.
        return;
      case "cite":
        void this.renderCite();
        break;
      case "fig":
        void this.renderFig();
        break;
      case "table":
        void this.renderTable();
        break;
      case "collab":
        this.renderCollab();
        break;
      case "history":
        this.renderHistory();
        break;
    }
  }

  invalidate(docType: string): void {
    delete this.figCache[docType];
    delete this.projectFigCache[docType];
    delete this.tableCache[docType];
  }

  private async renderCite(): Promise<void> {
    this.opts.panel.innerHTML = `<div class="insert-panel-body" id="citations-panel-mount"></div>`;
    const mount = this.opts.panel.querySelector<HTMLElement>(
      "#citations-panel-mount",
    );
    if (!mount) return;
    if (!this.citationsPanel) {
      this.citationsPanel = new CitationsPanel({
        container: mount,
        insertAtCursor: (snippet) => this.opts.insertAtCursor(snippet),
      });
    } else {
      // Re-attach to a fresh container (panel was rebuilt).
      this.citationsPanel.attach(mount);
    }
    await this.citationsPanel.render();
  }

  private async renderFig(): Promise<void> {
    const docType = this.opts.getDocType();
    this.setLoading("Figures");
    if (!this.figCache[docType]) {
      try {
        this.figCache[docType] = (await listFigures(docType)).figures;
      } catch (err) {
        this.setError(`Failed to load figures: ${err}`);
        return;
      }
    }
    this.renderList(
      "figures",
      this.figCache[docType].map((figure) => ({
        label: figure.name,
        sub: figure.label ? `\\ref{${figure.label}}` : "",
        insert: figure.insert,
        thumbnail_url: figure.thumbnail_url,
        media_ext: figure.media_ext,
        notice: figure.example
          ? controlsTranslate("exampleNotInPdf")
          : figure.media_path === null
          ? "No matching figure image found. Add an image with the same name as this caption (before the file extension)."
          : figure.media_path && !figure.thumbnail_url
            ? "Preview unavailable for this image."
            : "",
      })),
    );
    let projectError = "";
    if (!this.projectFigCache[docType]) {
      try {
        this.projectFigCache[docType] = (await listProjectFigures(docType)).figures;
      } catch (err) {
        projectError = `Failed to load project figures: ${err}`;
      }
    }
    // The user switched panes while the project list loaded.
    if (this.active !== null && this.active !== "fig") return;
    this.renderProjectFigures(docType, this.projectFigCache[docType] || [], projectError);
  }

  /** Figures saved elsewhere in the project (FigRecipe, scripts, figures/):
   * Insert copies one into the document's caption_and_media and puts its
   * reference at the cursor, so a just-made figure is two clicks away. */
  private renderProjectFigures(
    docType: string,
    figures: ProjectFigure[],
    error: string,
  ): void {
    const section = document.createElement("div");
    // A scrolling body of its own, first: a figure just made is the one the
    // author is looking for; the document's captions follow below.
    section.className = "insert-panel-body insert-panel-project";
    section.dataset.projectFigures = "";
    const intro = error
      ? `<p class="insert-panel-error" role="status">${escapeHtml(error)}</p>`
      : figures.length === 0
        ? `<p class="insert-panel-empty">No figures elsewhere in this project yet. Save a figure in FigRecipe and it appears here.</p>`
        : `<p class="insert-panel-empty">Insert links the image into the manuscript and adds its reference at the cursor.</p>`;
    const rows = figures
      .map((figure, index) => {
        const thumb = figure.thumbnail_url
          ? `<img class="insert-item-thumb" src="${escapeAttr(resourceUrl(figure.thumbnail_url))}" alt="" loading="lazy" />`
          : `<div class="insert-item-thumb insert-item-thumb--empty">${escapeHtml(figure.ext.toUpperCase().replace(".", ""))}</div>`;
        const status = figure.label
          ? `<div class="insert-item-sub">In manuscript as \\ref{${escapeHtml(figure.label)}}</div>`
          : "";
        return `
        <div class="insert-item insert-item--thumb" data-project-index="${index}">
          ${thumb}
          <div class="insert-item-meta">
            <div class="insert-item-label">${escapeHtml(figure.name)}</div>
            <div class="insert-item-sub" title="${escapeAttr(figure.path)}">${escapeHtml(figure.path)}</div>
            ${status}
            ${figure.label ? "" : `<textarea class="insert-item-caption" rows="2" data-project-caption
              placeholder="${escapeAttr(controlsTranslate("captionDraft"))}"
              aria-label="${escapeAttr(controlsTranslate("caption"))}"></textarea>`}
            <button type="button" class="insert-item-action" data-project-insert>${figure.label ? "Insert reference" : "Insert"}</button>
          </div>
        </div>`;
      })
      .join("");
    section.innerHTML = `
      <div class="insert-panel-header">Project figures</div>
      ${intro}
      ${rows ? `<div class="insert-panel-body--grid">${rows}</div>` : ""}
    `;
    this.opts.panel.prepend(section);
    section
      .querySelectorAll<HTMLElement>("[data-project-index]")
      .forEach((el) => {
        const figure = figures[Number(el.dataset.projectIndex)];
        const action = el.querySelector<HTMLButtonElement>("[data-project-insert]");
        action?.addEventListener("click", async (event) => {
          event.stopPropagation();
          action.disabled = true;
          action.textContent = "Inserting…";
          try {
            const caption = el.querySelector<HTMLTextAreaElement>("[data-project-caption]");
            const result = await addProjectFigure(figure.path, docType, caption?.value.trim());
            this.opts.insertAtCursor(result.insert);
            this.invalidate(docType);
            if (this.active === "fig" || this.active === null) void this.renderFig();
          } catch (err) {
            action.disabled = false;
            action.textContent = figure.label ? "Insert reference" : "Insert";
            const notice = document.createElement("div");
            notice.className = "insert-item-sub insert-item-notice";
            notice.setAttribute("role", "status");
            notice.textContent = `Could not insert this figure: ${err}`;
            (el.querySelector(".insert-item-meta") || el).appendChild(notice);
          }
        });
      });
  }

  private async renderTable(): Promise<void> {
    const docType = this.opts.getDocType();
    this.setLoading("Tables");
    if (!this.tableCache[docType]) {
      try {
        this.tableCache[docType] = (await listTables(docType)).tables;
      } catch (err) {
        this.setError(`Failed to load tables: ${err}`);
        return;
      }
    }
    this.renderList(
      "tables",
      this.tableCache[docType].map((table) => ({
        label: table.name,
        sub: table.label ? `\\ref{${table.label}}` : "",
        insert: table.insert,
        thumbnail_url: table.thumbnail_url,
        media_ext: table.media_ext,
        notice: table.example ? controlsTranslate("exampleNotInPdf") : "",
      })),
    );
  }

  private renderHistory(): void {
    // Operator 2026-10-24: no in-panel title — the rail selector already
    // says "History", so a second heading is redundant.
    this.opts.panel.innerHTML = `
      <div class="insert-panel-body">
        <p class="insert-panel-empty">Git history integration lands in a later PR.</p>
      </div>
    `;
  }

  private renderCollab(): void {
    // Operator 2026-10-24 (slice 1: presence): hub-mounted mode shows live
    // presence from the Hub session backend instead of the old static copy.
    // Standalone keeps the push-to-Hub pointer. No fake presence.
    const onHub =
      document.querySelector<HTMLElement>(".writer-app")?.dataset.appMode ===
      "hub";
    const projectRef = onHub ? projectRefFromLocation() : null;
    if (!onHub || !projectRef) {
      // No in-panel title (rail already says "Collaboration" — #483 rule).
      this.opts.panel.innerHTML = `
      <div class="insert-panel-body insert-panel-info">
        <p>
          This project is opened standalone, not through SciTeX Hub.
          Open it from Hub to review and merge changes together — Hub is
          where collaboration lives (2026-10-23).
        </p>
      </div>
    `;
      return;
    }
    this.opts.panel.innerHTML = `
      <div class="insert-panel-body insert-panel-info">
        <p>Here now<span data-presence-count></span>:</p>
        <ul data-presence-list><li class="insert-panel-empty">Connecting…</li></ul>
      </div>
    `;
    startPresence(this.opts.panel, projectRef, this.opts.getDocType());
  }

  private setLoading(title: string): void {
    this.opts.panel.innerHTML = `
      <div class="insert-panel-header">${title}</div>
      <div class="insert-panel-body"><p class="insert-panel-empty">Loading…</p></div>
    `;
  }

  private setError(msg: string): void {
    this.opts.panel.innerHTML = `
      <div class="insert-panel-header">Error</div>
      <div class="insert-panel-body"><p class="insert-panel-error">${escapeHtml(msg)}</p></div>
    `;
  }

  private renderList(
    kind: "figures" | "tables",
    items: Array<{
      label: string;
      sub: string;
      notice?: string;
      insert: string;
      thumbnail_url?: string | null;
      media_ext?: string | null;
    }>,
  ): void {
    if (items.length === 0) {
      this.opts.panel.innerHTML = `
      <div class="insert-panel-body insert-panel-info" role="status">
        <p class="insert-panel-empty">No ${kind} found for this document.</p>
        <p class="insert-panel-empty">Choose a different project or document, or add ${kind === "figures" ? "figure images and matching .tex captions" : "table .tex captions and any associated data"} in <code>contents/${kind}/caption_and_media</code>.</p>
      </div>
    `;
      return;
    }
    const anyThumbnail = items.some((i) => i.thumbnail_url);
    const listHtml = items
      .map((item, index) => {
        const thumb = item.thumbnail_url
          ? `<img class="insert-item-thumb" src="${escapeAttr(resourceUrl(item.thumbnail_url))}" alt="" loading="lazy" />`
          : anyThumbnail
            ? `<div class="insert-item-thumb insert-item-thumb--empty">${escapeHtml((item.media_ext || "").toUpperCase().replace(".", ""))}</div>`
            : "";
        return `
        <div class="insert-item ${anyThumbnail ? "insert-item--thumb" : ""}"
             draggable="true"
             data-index="${index}"
             data-insert="${escapeAttr(item.insert)}"
             title="Drag into the editor to insert">
          ${thumb}
          <div class="insert-item-meta">
            <div class="insert-item-label">${escapeHtml(item.label)}</div>
            ${item.notice ? `<div class="insert-item-sub insert-item-notice" role="status" data-media-status>${escapeHtml(item.notice)}</div>` : ""}
            ${item.sub && item.sub !== item.insert ? `<div class="insert-item-sub">${escapeHtml(item.sub)}</div>` : ""}
            <div class="insert-item-snippet">${escapeHtml(item.insert)}</div>
            <button type="button" class="insert-item-action" draggable="false">Insert reference</button>
          </div>
        </div>`;
      })
      .join("");
    // Operator 2026-10-24: no in-panel title or count heading — the rail
    // selector already names the view, so a second heading is redundant.
    // The drag hint stays: it is functional guidance, not a title.
    this.opts.panel.innerHTML = `
      <div class="insert-panel-drag-hint">Drag into the editor or use Insert reference.</div>
      <div class="insert-panel-body insert-panel-body--${anyThumbnail ? "grid" : "list"}">${listHtml}</div>
    `;
    // Operator 2026-10-24: no surprise insertion — clicking an item does
    // nothing; drag carries the \ref payload (shared MIME with cite).
    this.opts.panel
      .querySelectorAll<HTMLElement>(".insert-item")
      .forEach((el) => {
        const image = el.querySelector<HTMLImageElement>("img.insert-item-thumb");
        image?.addEventListener("error", () => {
          const placeholder = document.createElement("div");
          placeholder.className = "insert-item-thumb insert-item-thumb--empty";
          placeholder.setAttribute("aria-hidden", "true");
          placeholder.textContent = "—";
          image.replaceWith(placeholder);
          const notice = el.querySelector<HTMLElement>("[data-media-status]") || document.createElement("div");
          notice.className = "insert-item-sub insert-item-notice";
          notice.dataset.mediaStatus = "";
          notice.setAttribute("role", "status");
          notice.textContent = "Preview unavailable. Check that the source file exists and can be opened.";
          (el.querySelector(".insert-item-meta") || el).appendChild(notice);
        }, { once: true });
        const action = el.querySelector<HTMLButtonElement>(".insert-item-action");
        action?.addEventListener("click", (event) => {
          event.stopPropagation();
          const snippet = el.dataset.insert;
          if (snippet) this.opts.insertAtCursor(snippet);
        });
        action?.addEventListener("dragstart", (event) => event.preventDefault());
        el.addEventListener("dragstart", (e) => {
          const snippet = el.dataset.insert || "";
          if (!snippet || !e.dataTransfer) return;
          e.dataTransfer.setData(INSERT_MIME, snippet);
          e.dataTransfer.setData("text/plain", snippet);
          e.dataTransfer.effectAllowed = "copy";
          el.classList.add("dragging");
        });
        el.addEventListener("dragend", () => {
          el.classList.remove("dragging");
        });
      });
  }
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function escapeAttr(text: string): string {
  return escapeHtml(text).replace(/'/g, "&#39;");
}
