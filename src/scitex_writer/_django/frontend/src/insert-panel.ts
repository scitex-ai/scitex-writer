/**
 * Icon-bar insert panel — Cite / Fig / Table / History tabs between the
 * Monaco editor and the PDF preview. A figure or table is a card with its
 * picture: drag it into the text (or press Enter on it); a click never edits.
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
import { insertText } from "./insert-i18n";
import { stopPresence } from "./presence";

export type InsertPaneId =
  | "pdf"
  | "cite"
  | "fig"
  | "table"
  | "collab"
  | "history"
  | "details";

export const INSERT_MIME = "application/x-scitex-insert";
/** A figure of the project that is not in the paper yet: its path. */
export const FIGURE_MIME = "application/x-scitex-project-figure";
export const CITE_MIME = "application/x-scitex-cite"; // legacy, kept reading

interface PanelOptions {
  bar: HTMLElement;
  panel: HTMLElement;
  getDocType: () => string;
  /** False when the text cannot be changed now. */
  insertAtCursor: (snippet: string) => boolean;
  /** Operator 2026-10-23: the rail switches the large preview pane
   * instead of expanding beside it. When set, rail clicks delegate to
   * the host switcher; otherwise the legacy expand/collapse runs. */
  onSelect?: (pane: InsertPaneId) => void;
  /** Fills the History pane: what changed in the open section, who approved the paper. */
  renderHistory: (pane: HTMLElement) => void;
  renderPeople: (pane: HTMLElement) => Promise<void>;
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
      case "details":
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
    this.setLoading();
    if (!this.figCache[docType]) {
      try {
        this.figCache[docType] = (await listFigures(docType)).figures;
      } catch (err) {
        console.error("[insert] figures", err);
        this.setError(insertText("figuresFailed"));
        return;
      }
    }
    let failed = false;
    if (!this.projectFigCache[docType]) {
      try {
        this.projectFigCache[docType] = (await listProjectFigures(docType)).figures;
      } catch (err) {
        console.error("[insert] figures of the project", err);
        failed = true;
      }
    }
    // The user switched panes while the lists loaded.
    if (this.active !== null && this.active !== "fig") return;
    const own = this.figCache[docType].map((figure) => card(figure, figure.media_path === null));
    const project = this.projectFigCache[docType] ?? [];
    this.show(
      connection(project),
      group("figures", own, insertText(own.length ? "drag" : "noFigures")),
      this.projectGroup(project.filter((figure) => !figure.label), failed),
    );
  }

  /** Figures saved elsewhere in the project (FigRecipe, scripts, figures/). */
  private projectGroup(figures: ProjectFigure[], failed: boolean): HTMLElement | null {
    if (!failed && figures.length === 0) return null;
    const said = insertText(failed ? "projectFailed" : "dragProject");
    const cards = figures.map((figure) => projectCard(figure, () => this.addAtCursor(figure.path)));
    const section = group("projectFigures", cards, said);
    section.dataset.projectFigures = "";
    return section;
  }

  /** Puts a figure of the project into the paper; its reference, or null when that failed. */
  async addToPaper(path: string): Promise<string | null> {
    const docType = this.opts.getDocType();
    const place = [...this.opts.panel.querySelectorAll<HTMLElement>("[data-path]")].find(
      (one) => one.dataset.path === path,
    );
    if (place) say(place, insertText("adding"));
    try {
      const caption = place?.querySelector<HTMLTextAreaElement>("[data-project-caption]")?.value.trim();
      const { insert } = await addProjectFigure(path, docType, caption);
      this.invalidate(docType);
      if (this.active === "fig" || this.active === null) void this.renderFig();
      return insert;
    } catch (err) {
      console.error("[insert] figure not added", err);
      if (place) say(place, insertText("notAdded"));
      return null;
    }
  }

  private async addAtCursor(path: string): Promise<void> {
    const reference = await this.addToPaper(path);
    if (reference && !this.opts.insertAtCursor(reference)) this.sayReadOnly();
  }

  /** The figure is in the paper now, and the text did not take its number. */
  sayReadOnly(): void {
    const said = document.createElement("p");
    said.className = "insert-panel-error";
    said.setAttribute("role", "status");
    said.textContent = insertText("readOnly");
    this.opts.panel.prepend(said);
  }

  private async renderTable(): Promise<void> {
    const docType = this.opts.getDocType();
    this.setLoading();
    if (!this.tableCache[docType]) {
      try {
        this.tableCache[docType] = (await listTables(docType)).tables;
      } catch (err) {
        console.error("[insert] tables", err);
        this.setError(insertText("tablesFailed"));
        return;
      }
    }
    if (this.active !== null && this.active !== "table") return;
    const cards = this.tableCache[docType].map((table) => card(table, false));
    this.show(group("", cards, insertText(cards.length ? "drag" : "noTables")));
  }

  private show(...parts: (HTMLElement | null)[]): void {
    const body = document.createElement("div");
    body.className = "insert-panel-body";
    body.append(...parts.filter((part) => part !== null));
    this.opts.panel.replaceChildren(body);
    for (const one of body.querySelectorAll<HTMLElement>("[data-insert]")) {
      const snippet = one.dataset.insert ?? "";
      draggable(one, INSERT_MIME, snippet, () => this.opts.insertAtCursor(snippet));
    }
  }

  private renderHistory(): void {
    const pane = document.createElement("div");
    pane.className = "insert-panel-body history-pane";
    this.opts.panel.replaceChildren(pane);
    this.opts.renderHistory(pane);
  }

  private renderCollab(): void {
    const pane = document.createElement("div");
    pane.className = "insert-panel-body";
    this.opts.panel.replaceChildren(pane);
    this.opts.renderPeople(pane).catch((err) => {
      console.error("[insert] people", err);
      if (pane.isConnected) this.setError(insertText("peopleFailed"));
    });
  }

  private setLoading(): void {
    this.message("insert-panel-empty", insertText("loading"));
  }

  private setError(said: string): void {
    this.message("insert-panel-error", said);
  }

  private message(kind: string, said: string): void {
    const line = document.createElement("p");
    line.className = kind;
    line.textContent = said;
    this.opts.panel.replaceChildren(line);
  }
}

/** Whether figures of FigRecipe arrive here. */
function connection(figures: ProjectFigure[]): HTMLElement {
  const connected = figures.some((figure) => figure.recipe);
  const line = document.createElement("p");
  line.className = "insert-panel-source";
  line.classList.toggle("is-connected", connected);
  line.textContent = insertText(connected ? "connected" : "notConnected");
  return line;
}

function group(title: "figures" | "projectFigures" | "", cards: HTMLElement[], said: string): HTMLElement {
  const section = document.createElement("section");
  if (title) {
    const head = document.createElement("h3");
    head.className = "insert-panel-title";
    head.textContent = insertText(title);
    section.append(head);
  }
  const hint = document.createElement("p");
  hint.className = "insert-panel-drag-hint";
  hint.textContent = said;
  const grid = document.createElement("div");
  grid.className = "insert-panel-body--grid";
  grid.append(...cards);
  section.append(hint, grid);
  return section;
}

/** A figure or a table of the document. */
function card(entry: MediaEntry, noImage: boolean): HTMLElement {
  const made = pictureCard(entry.caption || entry.name, entry.thumbnail_url, entry.media_ext);
  made.dataset.insert = entry.insert;
  made.title = entry.name;
  if (entry.example) say(made, controlsTranslate("exampleNotInPdf"));
  else if (noImage) say(made, insertText("noImage"));
  else if (entry.media_path && !entry.thumbnail_url) say(made, insertText("noPreview"));
  return made;
}

function projectCard(figure: ProjectFigure, onEnter: () => void): HTMLElement {
  const made = pictureCard(figure.name, figure.thumbnail_url, figure.ext);
  made.dataset.path = figure.path;
  made.title = figure.path;
  draggable(made, FIGURE_MIME, figure.path, onEnter);
  made.append(captionField(made));
  return made;
}

/** What the figure is to be called in the paper. */
function captionField(made: HTMLElement): HTMLElement {
  const field = document.createElement("textarea");
  field.className = "insert-item-caption";
  field.rows = 2;
  field.dataset.projectCaption = "";
  field.placeholder = controlsTranslate("captionDraft");
  field.setAttribute("aria-label", controlsTranslate("caption"));
  // While somebody writes here, the mouse selects words and drags no card.
  field.addEventListener("focus", () => (made.draggable = false));
  field.addEventListener("blur", () => (made.draggable = true));
  return field;
}

function pictureCard(name: string, url?: string | null, ext?: string | null): HTMLElement {
  const made = document.createElement("div");
  made.className = "insert-item insert-item--thumb";
  const label = document.createElement("div");
  label.className = "insert-item-label";
  label.textContent = name;
  made.append(url ? picture(made, url) : noPicture(ext), label);
  return made;
}

function picture(made: HTMLElement, url: string): HTMLElement {
  const image = document.createElement("img");
  image.className = "insert-item-thumb";
  image.alt = "";
  image.loading = "lazy";
  // The card is dragged, not its picture.
  image.draggable = false;
  image.src = resourceUrl(url);
  const broken = (): void => {
    image.replaceWith(noPicture("—"));
    say(made, insertText("broken"));
  };
  image.addEventListener("error", broken, { once: true });
  return image;
}

function noPicture(ext?: string | null): HTMLElement {
  const place = document.createElement("div");
  place.className = "insert-item-thumb insert-item-thumb--empty";
  place.textContent = (ext ?? "").toUpperCase().replace(".", "");
  return place;
}

/** One line under the name of a card. */
function say(made: HTMLElement, words: string): void {
  let line = made.querySelector<HTMLElement>(".insert-item-notice");
  if (!line) {
    line = document.createElement("div");
    line.className = "insert-item-sub insert-item-notice";
    line.setAttribute("role", "status");
    made.append(line);
  }
  line.textContent = words;
}

/** Dragged into the text, or Enter for who uses no mouse. A click does nothing. */
function draggable(made: HTMLElement, mime: string, what: string, onEnter: () => void): void {
  made.draggable = true;
  made.tabIndex = 0;
  made.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.target !== made) return;
    event.preventDefault();
    onEnter();
  });
  made.addEventListener("dragstart", (event) => {
    if (!event.dataTransfer) return;
    event.dataTransfer.setData(mime, what);
    if (mime === INSERT_MIME) event.dataTransfer.setData("text/plain", what);
    event.dataTransfer.effectAllowed = "copy";
    made.classList.add("dragging");
  });
  made.addEventListener("dragend", () => made.classList.remove("dragging"));
}
