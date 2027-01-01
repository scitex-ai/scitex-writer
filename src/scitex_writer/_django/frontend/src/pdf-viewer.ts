/**
 * PDF pane — LivePaper rich provider + SDK rendering through a Writer adapter.
 *
 * The consumer adapter owns Writer API/auth and annotation DTO translation.
 * The existing public class surface stays stable, so
 * existing callers (viewer.ts, index.ts, compile.ts) are untouched:
 *   load / renderPlaceholder / clear / setZoom / setFitWidth / goToPage / zoomPercent
 *
 * Zoom/fit/scroll delegate to L1 (setScale / fitWidth / scrollToPage). On top it
 * adds the pen-annotation loop: L1 hooks (onPenInput / onRegionSelect) →
 * AnnotationStore (the writer-owned neutral port) → setMarks echo. The store is
 * the SSoT the controlled overlay renders from; producers mutate it, consumers
 * read `annotations()` / `exportMarkdown()`.
 */

import {
  type Mark,
  type PdfRect,
  type PdfTool,
  type PdfViewerApi,
  type PenInput,
} from "@scitex/sdk/ui/pdf-viewer";

import { apiGet, resourceUrl, postAnnotation } from "./api";
import {
  ANNOTATION_CATEGORIES,
  type Annotation,
  type AnnotationCategory,
  AnnotationStore,
  type AnnotationTool,
  CATEGORY_ICONS,
  CATEGORY_LABELS,
  type EditorMode,
} from "./annotations";
import type { CommentKeeping } from "./comment-keeping";
import { labelText } from "./comments-i18n";
import { type ContextMenuItem, showContextMenu } from "./context-menu";

import { isMobileViewport } from "./mobile";
import { shownTextRange } from "./pdf-text-fit";
import type { SectionPage } from "./same-place";
import { type ContentFit, createWriterPdfViewer } from "./rich-pdf-adapter";

interface PDFViewerOptions {
  container: HTMLElement;
  /** Called when a new annotation is created (for the comment/details panel). */
  onAnnotate?: (annotation: Annotation) => void;
  /** Keeps the comments with the paper; without it they live in this window. */
  keeping?: CommentKeeping;
  /** Called when the comments of another PDF, or newer ones, are there. */
  onComments?: () => void;
}

/** L1 pen tool → annotation tool (L1 has no underline/box: rect ↦ box). */
const TOOL_L1_TO_ANN: Record<PdfTool, AnnotationTool> = {
  highlight: "highlight",
  rect: "box",
  freehand: "freehand",
  circle: "circle",
  arrow: "arrow",
};

/** Annotation tool → L1 pen tool (box ↦ rect; underline has no L1 equivalent yet). */
const TOOL_ANN_TO_L1: Partial<Record<AnnotationTool, PdfTool>> = {
  highlight: "highlight",
  box: "rect",
  freehand: "freehand",
  circle: "circle",
  arrow: "arrow",
};

const MIN_SCALE = 0.4;
const MAX_SCALE = 3;
/** Between the text of a PDF and the edge of a phone, in CSS px. */
const TEXT_GUTTER = 8;
/**
 * Which fit the PDF pane gets. On a phone layout a whole sheet's text is too
 * small to read (a 390px phone showed the abstract a third of the screen high,
 * wide margins around it), so "fit" means fitting the page's text block. The
 * desktop layout keeps fitting the whole sheet, however narrow its pane.
 *
 * @param mobileLayout - the phone layout is active (mobile.ts breakpoint)
 * @param width - the pane's width in CSS px (0 before it is laid out)
 */
export function fitModeFor(
  mobileLayout: boolean,
  width: number,
): "content" | "sheet" {
  return mobileLayout && width > 0 ? "content" : "sheet";
}

export class PDFViewer {
  private readonly container: HTMLElement;
  private readonly api: PdfViewerApi;
  private readonly store = new AnnotationStore();
  private readonly onAnnotate?: (annotation: Annotation) => void;
  private readonly keeping?: CommentKeeping;
  private readonly onComments?: () => void;
  /** The PDF whose comments are kept; empty for the preview of a section. */
  private keptPaper = "";
  /** Of which PDF the comments on the screen are. */
  private commentsOf = "";
  private activeCategory: AnnotationCategory = "highlight";
  private activeTool: AnnotationTool = "highlight";
  private currentMode: EditorMode = "read";
  private currentDocType = "manuscript";
  private currentEndpoint = "";
  private loadSequence = 0;
  private loading: Promise<boolean> = Promise.resolve(true);
  /** Where the sections begin, and in which loaded PDF. */
  private pages: Promise<SectionPage[]> = Promise.resolve([]);
  private pagesOf = -1;
  private placeholder: HTMLElement | null = null;
  private emptyText = { message: "No PDF available.", hint: "Click Compile to generate." };
  /** The page follows the pane's width until the user picks a zoom. */
  private followsWidth = true;
  private fittedWidth = 0;
  private refitTimer: number | null = null;

  constructor(options: PDFViewerOptions) {
    this.container = options.container;
    this.container.classList.add("pdf-viewer-host");
    this.onAnnotate = options.onAnnotate;
    this.keeping = options.keeping;
    this.onComments = options.onComments;
    this.api = createWriterPdfViewer({
      container: this.container,
      hooks: {
        onPenInput: (input) => {
          // SDK rect gestures also emit onRegionSelect; persist exactly once.
          if (input.tool !== "rect") this.handlePen(input);
        },
        onRegionSelect: (region) => this.handleRegion(region),
      },
    }, {
      getDocType: () => this.currentDocType,
      canMutate: (action) => action === "mark-create" || action === "region-select" ? this.currentMode === "markup" : true,
      onPortError: (error) => console.warn("[writer-pdf] annotation port failed:", error),
    });
    this.container.addEventListener("contextmenu", (e) =>
      this.handleContextMenu(e),
    );
    this.refitOnResize();
  }

  /**
   * Re-fit the page when the pane changes width without the window doing so,
   * e.g. a host opens a side panel beside writer: a page fitted to the old
   * width would otherwise run past the pane's edge.
   */
  private refitOnResize(): void {
    if (typeof ResizeObserver === "undefined") return;
    new ResizeObserver(() => {
      const width = this.container.clientWidth;
      if (!this.followsWidth || !this.currentEndpoint || width === 0) return;
      if (Math.abs(width - this.fittedWidth) < 8) return;
      if (this.refitTimer) window.clearTimeout(this.refitTimer);
      this.refitTimer = window.setTimeout(() => {
        this.refitTimer = null;
        this.fittedWidth = this.container.clientWidth;
        void this.fit();
      }, 150);
    }).observe(this.container);
  }

  /** `paper` is "manuscript", or "manuscript.ja" for a translation's own PDF. */
  async load(paper: string): Promise<boolean> {
    this.currentDocType = paper;
    this.keptPaper = this.keeping ? paper : "";
    this.commentsOf = "";
    const [docType, language] = paper.split(".");
    const chosen = language ? `&language=${encodeURIComponent(language)}` : "";
    return this.loadResource(`api/pdf?doc_type=${encodeURIComponent(docType)}${chosen}`);
  }

  async loadPreview(previewId: string): Promise<boolean> {
    this.currentDocType = `section-${previewId}`;
    this.keptPaper = this.commentsOf = "";
    return this.loadResource(`api/preview/pdf?preview_id=${encodeURIComponent(previewId)}`);
  }

  get downloadUrl(): string {
    return this.currentEndpoint ? resourceUrl(`${this.currentEndpoint}&download=1&t=${Date.now()}`) : "";
  }

  private loadResource(endpoint: string): Promise<boolean> {
    const sequence = ++this.loadSequence;
    if (endpoint !== this.currentEndpoint) {
      this.store.replaceAll([]);
      this.onComments?.();
    }
    this.currentEndpoint = endpoint;
    this.container.style.visibility = "hidden";
    const load = async (): Promise<boolean> => {
      if (sequence !== this.loadSequence) return false;
      this.clearPlaceholder();
      try {
        await this.api.load(resourceUrl(`${endpoint}&t=${Date.now()}`));
        await this.fit();
        this.followsWidth = true;
        this.fittedWidth = this.container.clientWidth;
        if (sequence !== this.loadSequence) return false;
        this.container.style.visibility = "";
        this.echoMarks();
        this.keeping?.shows();
        void this.refreshComments();
        return true;
      } catch (err) {
        if (sequence === this.loadSequence) {
          console.warn("[pdf-viewer] load failed:", err);
          this.container.style.visibility = "";
          this.currentEndpoint = ""; // nothing to download or to re-fit
          this.container.replaceChildren(); // no page of the PDF before
          this.renderPlaceholder();
        }
        return false;
      }
    };
    this.loading = this.loading.then(load, load);
    return this.loading;
  }

  /** What the pane says while it has no PDF. */
  setEmptyText(message: string, hint: string): void {
    this.emptyText = { message, hint };
    if (this.placeholder) this.renderPlaceholder();
  }

  renderPlaceholder(message = this.emptyText.message): void {
    this.clearPlaceholder();
    const el = document.createElement("div");
    el.className = "pdf-placeholder";
    const text = document.createElement("p");
    text.textContent = message;
    const hint = document.createElement("p");
    hint.className = "hint";
    hint.textContent = this.emptyText.hint;
    el.append(text, hint);
    this.container.appendChild(el);
    this.placeholder = el;
  }

  private clearPlaceholder(): void {
    this.placeholder?.remove();
    this.placeholder = null;
  }

  clear(): void {
    this.loadSequence += 1;
    this.currentEndpoint = "";
    this.container.style.visibility = "hidden";
    this.store.replaceAll([]);
    this.echoMarks();
    this.container.replaceChildren();
    this.placeholder = null;
  }

  setZoom(delta: number): void {
    const next = Math.max(
      MIN_SCALE,
      Math.min(MAX_SCALE, this.api.getScale() + delta),
    );
    this.followsWidth = false;
    void this.api.setScale(next);
  }

  setFitWidth(): void {
    this.followsWidth = true;
    this.fittedWidth = this.container.clientWidth;
    void this.fit();
  }

  /** Fit the sheet to the pane, or in the phone layout its text block. */
  private async fit(): Promise<void> {
    const fitContent = (this.api as ContentFit).fitContentWidth;
    const mode = fitModeFor(isMobileViewport(), this.container.clientWidth);
    if (mode !== "content" || !fitContent) return this.api.fitWidth();
    await fitContent.call(this.api);
    await this.fitWithoutMargin();
  }

  /** Once more without a mark in the margin, so that the lines fill the pane. */
  private async fitWithoutMargin(): Promise<void> {
    const [left, right] = shownTextRange(this.container);
    const room = this.container.clientWidth - 2 * TEXT_GUTTER;
    const wider = room / (right - left);
    if (!(right > left) || !(wider > 1.02)) return;
    await this.api.setScale(this.api.getScale() * wider);
    this.container.scrollLeft = Math.max(0, left * wider - TEXT_GUTTER);
  }

  /** Scroll a 1-based page into view (the Hints "jump to page" anchor). */
  goToPage(page: number): void {
    this.api.scrollToPage(page);
  }

  /** The page in the middle of the pane, from 1; 0 when none is shown. */
  get pageShown(): number {
    const pane = this.container.getBoundingClientRect();
    if (!pane.height) return 0;
    const middle = pane.top + pane.height / 2;
    const pages = [...this.container.querySelectorAll<HTMLElement>(".stx-pdf-page")];
    return pages.findIndex((page) => page.getBoundingClientRect().bottom >= middle) + 1;
  }

  /** Where the sections begin in this PDF; empty for the preview of a section. */
  async sectionPages(): Promise<SectionPage[]> {
    await this.loading;
    if (!this.currentEndpoint.startsWith("api/pdf?")) return [];
    if (this.pagesOf !== this.loadSequence) {
      this.pagesOf = this.loadSequence;
      this.pages = apiGet<{ places: SectionPage[] }>(`${this.currentEndpoint}&places=1`).then(
        ({ places }) => places,
        (error) => {
          console.warn("[pdf-viewer] nobody says where the sections are", error);
          return [];
        },
      );
    }
    return this.pages;
  }

  get zoomPercent(): number {
    return Math.round(this.api.getScale() * 100);
  }

  // --- annotation layer -----------------------------------------------------

  /** Category applied to the next mark (the domain buttons). */
  setCategory(category: AnnotationCategory): void {
    this.activeCategory = category;
  }

  /** Active pen tool (maps annotation-tool naming onto L1's PdfTool). */
  setTool(tool: AnnotationTool): void {
    this.activeTool = tool;
    const t = TOOL_ANN_TO_L1[tool];
    if (t) this.api.setTool(t);
  }

  /**
   * Editor mode (ADR 0001 §2): Read/Review disable pen editing, Markup enables
   * it. Marks keep rendering in every mode — only the pen overlay's
   * interactivity toggles, via L1's `setInteractive` (scitex-ui-pdf-viewer-l1).
   * Guarded with `?.` so this is a no-op until that L1 method lands, keeping the
   * mode switch shippable in the meantime.
   */
  setMode(mode: EditorMode): void {
    this.currentMode = mode;
    const interactive = mode === "markup";
    (
      this.api as { setInteractive?: (enabled: boolean) => void }
    ).setInteractive?.(interactive);
  }

  /** False: what is written beside this PDF is gone with the window. */
  get keepsComments(): boolean {
    return this.keptPaper !== "";
  }

  /** What others wrote meanwhile. Marks and words of this page stay. */
  async refreshComments(): Promise<void> {
    const paper = this.keptPaper;
    if (!paper || !this.keeping || !this.currentEndpoint) return;
    try {
      const newer = await this.keeping.read(paper, () => this.store.list());
      if (!newer || paper !== this.keptPaper) return;
      // Nothing new: who marks words in the list to copy them keeps the marking.
      if (this.commentsOf === paper && this.store.isSame(newer)) return;
      this.commentsOf = paper;
      this.store.replaceAll(newer);
      this.echoMarks();
      this.onComments?.();
    } catch (error) {
      console.warn("[pdf-viewer] the comments could not be read", error);
    }
  }

  annotations(): Annotation[] {
    return this.store.list();
  }

  /** Update an annotation's note text (from the comment box / voice input). */
  setAnnotationText(id: string, text: string): void {
    this.store.update(id, { text });
    if (this.keptPaper) this.keeping?.change(id, { text });
    this.echoMarks();
  }

  /** Re-categorize an existing annotation (the row right-click menu). */
  setAnnotationCategory(id: string, category: AnnotationCategory): void {
    this.store.update(id, { category });
    if (this.keptPaper) this.keeping?.change(id, { category });
    this.echoMarks();
  }

  /** Done, or open again. */
  setAnnotationStatus(id: string, status: Annotation["status"]): void {
    this.store.update(id, { status });
    if (this.keptPaper) this.keeping?.change(id, { status });
    this.echoMarks();
  }

  answerAnnotation(id: string, text: string): void {
    const said = this.keptPaper ? this.keeping?.answer(id, text) : undefined;
    const answers = this.store.list().find((one) => one.id === id)?.answers ?? [];
    if (said) this.store.update(id, { answers: [...answers, said] });
  }

  removeAnnotation(id: string): void {
    this.store.remove(id);
    if (this.keptPaper) this.keeping?.remove(id);
    this.echoMarks();
  }

  exportMarkdown(title?: string): string {
    return this.store.toMarkdown(title);
  }

  destroy(): void {
    this.api.destroy();
  }

  private handlePen(input: PenInput): void {
    const first = input.path[0];
    if (!first) return;
    const ann = this.store.add(
      {
        page: input.page,
        anchor: { page: input.page, pdfX: first.x, pdfY: first.y },
        path: input.path.map((pt) => [pt.x, pt.y] as [number, number]),
        tool: TOOL_L1_TO_ANN[input.tool],
        category: this.activeCategory,
        text: "",
      },
      new Date().toISOString(),
    );
    this.drawn(ann);
  }

  private handleRegion(region: PdfRect): void {
    // Only turn a drag into a persistent box when the box tool is deliberately
    // active. Otherwise a stray drag (e.g. trying to select text) silently
    // created an undeletable rectangle — the reported surprise.
    if (this.activeTool !== "box") return;
    const ann = this.store.add(
      {
        page: region.page,
        anchor: { page: region.page, pdfX: region.x, pdfY: region.y },
        region: {
          page: region.page,
          x0: region.x,
          y0: region.y,
          x1: region.x + region.w,
          y1: region.y + region.h,
        },
        tool: "box",
        category: this.activeCategory,
        text: "",
      },
      new Date().toISOString(),
    );
    this.drawn(ann);
  }

  /**
   * Right-click on the PDF area (Markup mode only, operator request — "make
   * effective use of right-click to enrich the menu"): a quick category-pick
   * menu that drops a small marker at the exact click point, instead of
   * requiring toolbar tool+category selection then a drag.
   */
  private handleContextMenu(event: MouseEvent): void {
    if (this.currentMode !== "markup") return;
    const coords = this.api.getCoords(event.clientX, event.clientY);
    if (!coords) return;
    event.preventDefault();
    const items: ContextMenuItem[] = ANNOTATION_CATEGORIES.map((category) => ({
      label: labelText(CATEGORY_LABELS[category]),
      icon: CATEGORY_ICONS[category],
      onSelect: () => this.addQuickMark(coords, category),
    }));
    showContextMenu(event.clientX, event.clientY, items);
  }

  /** Drop a small square mark at a point (right-click quick-add). */
  private addQuickMark(
    coords: { page: number; pdfX: number; pdfY: number },
    category: AnnotationCategory,
  ): void {
    const { page, pdfX, pdfY } = coords;
    const size = 8;
    const ann = this.store.add(
      {
        page,
        anchor: { page, pdfX, pdfY },
        region: {
          page,
          x0: pdfX - size,
          y0: pdfY - size,
          x1: pdfX + size,
          y1: pdfY + size,
        },
        tool: "box",
        category,
        text: "",
      },
      new Date().toISOString(),
    );
    this.drawn(ann);
  }

  private drawn(ann: Annotation): void {
    this.echoMarks();
    if (this.keptPaper) this.keeping?.add(this.keptPaper, ann);
    this.onAnnotate?.(ann);
    this.postToBackend(ann);
  }

  /**
   * POST a freshly-created mark to the backend (ADR 0001 pen-tablet feedback
   * loop, spike 0 — docs/04_DESIGN_PDF_ANNOTATION_FEEDBACK_LOOP.md). Fire and
   * forget: a failed POST never blocks the client-side mark (it already
   * rendered via echoMarks) and is surfaced via console.warn, not swallowed.
   * Backend spike 0 is POST+GET only (no update endpoint yet), so this fires
   * once at creation; later text edits stay client-side-only until a future
   * spike adds PATCH. The category label is used as the initial comment when
   * the mark has none yet — the backend requires non-empty text, and the
   * category is a real fact about the mark, not invented prose.
   */
  private postToBackend(ann: Annotation): void {
    const region: Record<string, number> = ann.region
      ? {
          x0: ann.region.x0,
          y0: ann.region.y0,
          x1: ann.region.x1,
          y1: ann.region.y1,
        }
      : { pdfX: ann.anchor.pdfX, pdfY: ann.anchor.pdfY };
    postAnnotation({
      page: ann.page,
      doc_type: this.currentDocType,
      kind: "text_comment",
      payload: {
        text: ann.text.trim() || CATEGORY_LABELS[ann.category],
        category: ann.category,
        tool: ann.tool,
      },
      region,
    }).catch((err) => {
      console.warn("[pdf-viewer] postAnnotation failed:", err);
    });
  }

  private echoMarks(): void {
    this.api.setMarks(this.store.list().map((a) => this.toMark(a)));
  }

  private toMark(a: Annotation): Mark {
    const mark: Mark = {
      id: a.id,
      page: a.page,
      tool: TOOL_ANN_TO_L1[a.tool] ?? "highlight",
      label: a.text || undefined,
    };
    if (a.region) {
      mark.rect = {
        x: a.region.x0,
        y: a.region.y0,
        w: a.region.x1 - a.region.x0,
        h: a.region.y1 - a.region.y0,
      };
    }
    if (a.path) {
      mark.path = a.path.map(([x, y]) => ({ x, y }));
    }
    return mark;
  }
}
