/**
 * App-level annotation UI for the interactive paper editor (ADR 0001, slice 2).
 *
 * The pen loop (L1 viewer → AnnotationStore) is the neutral core; THIS is the
 * writer-app-specific chrome that makes it a research-review tool, kept out of
 * `@scitex/ui` L1 on purpose (scitex-ui's #274 guidance — the domain categories
 * are paper-review semantics, not a generic PDF concern):
 *   - a mode switch (Read / Markup / Review),
 *   - domain-category buttons (Claim / Issue / Citation-needed / Figure-check …),
 *   - pen-tool buttons (highlight / box / circle / arrow / freehand),
 *   - a per-comment text box,
 *   - Markdown export of the comment thread.
 *
 * It drives the viewer through a narrow structural interface (AnnotationController)
 * so the two stay decoupled — the UI never imports the PDF component.
 */

import { type Answer,
  ANNOTATION_CATEGORIES,
  type Annotation,
  type AnnotationCategory,
  type AnnotationTool,
  CATEGORY_ICONS,
  CATEGORY_LABELS,
  type EditorMode,
} from "./annotations";
import type { KeepingState } from "./comment-keeping";
import { commentText, labelText } from "./comments-i18n";
import { type ContextMenuItem, showContextMenu } from "./context-menu";

/** The slice of PDFViewer the annotation UI drives (structural — keeps them decoupled). */
export interface AnnotationController {
  setCategory(category: AnnotationCategory): void;
  setTool(tool: AnnotationTool): void;
  setMode(mode: EditorMode): void;
  annotations(): Annotation[];
  setAnnotationText(id: string, text: string): void;
  setAnnotationCategory(id: string, category: AnnotationCategory): void;
  setAnnotationStatus?(id: string, status: Annotation["status"]): void;
  /** Whether what is written here is kept with the paper. */
  readonly keepsComments?: boolean;
  goToPage?(page: number): void;
  answerAnnotation?(id: string, text: string): void;
  removeAnnotation(id: string): void;
  exportMarkdown(title?: string): string;
}

export interface AnnotationUIOptions {
  toolbar: HTMLElement;
  panel: HTMLElement;
  controller: AnnotationController;
  onPropose?: (thread: string) => boolean;
  /** Existing PDF menu owns open/close behavior when supplied. */
  menu?: { button: HTMLButtonElement; list: HTMLElement };
}

export interface AnnotationUIHandle {
  /** Wire to the viewer's onAnnotate — registers a freshly created mark. */
  onAnnotate(annotation: Annotation): void;
  /** The comments of another PDF, or newer ones, are there. */
  refresh(): void;
  /** Whether everything written here has reached the paper. */
  setKeeping(state: KeepingState): void;
}

interface ModeSpec {
  mode: EditorMode;
  icon: string;
  label: string;
}
interface ToolSpec {
  tool: AnnotationTool;
  icon: string;
  label: string;
}

const MODES: readonly ModeSpec[] = [
  { mode: "read", icon: "fa-book-open", label: "Select text" },
  { mode: "markup", icon: "fa-pen-nib", label: "Markup" },
  { mode: "review", icon: "fa-comments", label: "Review" },
];

const PEN_TOOLS: readonly ToolSpec[] = [
  { tool: "highlight", icon: "fa-highlighter", label: "Highlight" },
  { tool: "box", icon: "fa-vector-square", label: "Box" },
  { tool: "circle", icon: "fa-circle-notch", label: "Circle" },
  { tool: "arrow", icon: "fa-arrow-right", label: "Arrow" },
  { tool: "freehand", icon: "fa-pen", label: "Freehand" },
];

function nameOf(name: string, agent = false): string {
  return agent ? `${name} (${commentText("agent")})` : name || commentText("you");
}

function answerRow({ name, agent, text }: Answer): HTMLElement {
  const row = document.createElement("div");
  row.className = "annot-answer";
  const who = document.createElement("span");
  who.className = "annot-who";
  who.textContent = nameOf(name, agent);
  const words = document.createElement("p");
  words.className = "annot-words";
  words.textContent = text;
  row.append(who, words);
  return row;
}

function iconButton(icon: string, title: string): HTMLButtonElement {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "btn btn-icon btn-sm annot-btn";
  b.title = title;
  b.setAttribute("aria-label", title);
  b.innerHTML = `<i class="fas ${icon}"></i>`;
  return b;
}

export function mountAnnotationUI(opts: AnnotationUIOptions): AnnotationUIHandle {
  const { toolbar, panel, controller } = opts;
  let exported = true;
  let keeping: KeepingState = "saved";
  const line = document.createElement("p");
  line.className = "annot-only-here";
  line.setAttribute("role", "status");
  /** Answers somebody has begun: comment, and the words so far. */
  const answering = new Map<string, string>();
  window.addEventListener("beforeunload", (event) => {
    const onlyHere = !controller.keepsComments && !exported;
    const waiting = keeping !== "saved";
    const begun = [...answering.values()].some((words) => words.trim());
    if ((onlyHere && controller.annotations().length > 0) || waiting || begun) event.preventDefault();
  });

  // --- toolbar: one hamburger, menu holds modes / categories / tools.
  // Operator 2026-10-23: seventeen small buttons in a row are unreadable —
  // they live in a hamburger menu (like the PDF ops menu) with shortcuts.
  // The SAME button elements move into the menu, so existing wiring, IDs
  // and .active states keep working with exactly one action path each.
  toolbar.classList.add("annot-toolbar");
  toolbar.replaceChildren();

  const menuBtn = opts.menu?.button ?? iconButton("fa-bars", "Annotation tools");
  const menuList = opts.menu?.list ?? document.createElement("div");
  if (!opts.menu) {
    menuBtn.id = "btn-annot-menu";
    menuBtn.setAttribute("aria-haspopup", "menu");
    menuBtn.setAttribute("aria-expanded", "false");
    menuBtn.setAttribute("aria-controls", "annot-menu-list");
    menuList.id = "annot-menu-list";
    menuList.className = "annot-menu-list u-hidden";
    menuList.setAttribute("role", "menu");
  }

  const setMenuOpen = (open: boolean): void => {
    menuList.classList.toggle("u-hidden", !open);
    menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
  };
  const isMenuOpen = (): boolean => !menuList.classList.contains("u-hidden");
  if (!opts.menu) {
    menuBtn.addEventListener("click", (event) => {
      event.stopPropagation();
      setMenuOpen(!isMenuOpen());
    });
    document.addEventListener("click", (event) => {
      if (!isMenuOpen()) return;
      const target = event.target as HTMLElement | null;
      if (target && menuList.contains(target)) return;
      setMenuOpen(false);
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && isMenuOpen()) {
        setMenuOpen(false);
        menuBtn.focus();
      }
    });
  }

  // Menu sections keep the row groups' structure (and their .active
  // underline cues) with a heading + shortcut hints per item.
  function menuSection(label: string): HTMLElement {
    const section = document.createElement("div");
    section.className = "annot-menu-section";
    section.setAttribute("role", "group");
    section.setAttribute("aria-label", labelText(label));
    const heading = document.createElement("span");
    heading.className = "annot-menu-heading";
    heading.textContent = labelText(label);
    section.appendChild(heading);
    const row = document.createElement("div");
    row.className = "annot-menu-row";
    section.appendChild(row);
    menuList.appendChild(section);
    return row;
  }
  function menuify(button: HTMLButtonElement, shortcut?: string): void {
    button.setAttribute("role", "menuitem");
    if (shortcut) {
      const kbd = document.createElement("kbd");
      kbd.textContent = shortcut;
      button.appendChild(document.createTextNode(" "));
      button.appendChild(kbd);
    }
    button.addEventListener("click", () => setMenuOpen(false));
  }

  const modeRow = menuSection("On the PDF");
  const modeButtons = new Map<EditorMode, HTMLButtonElement>();
  const modeShortcuts: Record<EditorMode, string> = {
    read: "Alt+1",
    markup: "Alt+2",
    review: "Alt+3",
  };
  for (const spec of MODES) {
    const b = iconButton(spec.icon, labelText(spec.label));
    b.append(document.createTextNode(` ${labelText(spec.label)}`));
    b.addEventListener("click", () => setMode(spec.mode));
    modeButtons.set(spec.mode, b);
    menuify(b, modeShortcuts[spec.mode]);
    modeRow.appendChild(b);
  }

  const catRow = menuSection("Kind of comment");
  const catButtons = new Map<AnnotationCategory, HTMLButtonElement>();
  for (const category of ANNOTATION_CATEGORIES) {
    const b = iconButton(CATEGORY_ICONS[category], labelText(CATEGORY_LABELS[category]));
    b.dataset.category = category;
    b.append(document.createTextNode(` ${labelText(CATEGORY_LABELS[category])}`));
    b.addEventListener("click", () => setCategory(category));
    catButtons.set(category, b);
    menuify(b);
    catRow.appendChild(b);
  }

  const toolRow = menuSection("Mark with");
  const toolButtons = new Map<AnnotationTool, HTMLButtonElement>();
  // Alt+1/2/3 are modes; tools take Alt+4..8 in row order (Alt+T and Alt+D
  // already belong to the PDF menu; Alt+F opens the browser menu).
  const toolShortcutKeys = ["4", "5", "6", "7", "8"];
  PEN_TOOLS.forEach((spec, index) => {
    const b = iconButton(spec.icon, labelText(spec.label));
    b.append(document.createTextNode(` ${labelText(spec.label)}`));
    b.addEventListener("click", () => {
      setTool(spec.tool);
      setMode("markup");
    });
    toolButtons.set(spec.tool, b);
    const shortcut = `Alt+${toolShortcutKeys[index]}`;
    menuify(b, shortcut);
    toolRow.appendChild(b);
  });

  const actionRow = menuSection("All comments");
  const clearBtn = iconButton("fa-trash", labelText("Delete all"));
  clearBtn.append(document.createTextNode(` ${labelText("Delete all")}`));
  clearBtn.classList.add("annot-clear");
  clearBtn.addEventListener("click", clearAll);

  const exportBtn = iconButton("fa-file-arrow-down", labelText("Export"));
  exportBtn.append(document.createTextNode(` ${labelText("Export")}`));
  exportBtn.classList.add("annot-export");
  exportBtn.addEventListener("click", exportMarkdown);

  for (const b of [clearBtn, exportBtn]) {
    menuify(b);
    actionRow.appendChild(b);
  }

  if (!opts.menu) toolbar.append(menuBtn, menuList);

  // Shortcuts fire globally (menu open or closed) by delegating to the
  // menu buttons' own click handlers — one action path, like pdf-menu.
  function isEditableTarget(target: EventTarget | null): boolean {
    const el = target as HTMLElement | null;
    if (!el || typeof (el as HTMLElement).closest !== "function") return false;
    return Boolean(
      (el as HTMLElement).closest(
        "input, textarea, select, [contenteditable='true'], [contenteditable='']",
      ),
    );
  }
  document.addEventListener("keydown", (event) => {
    if (!event.altKey || event.ctrlKey || event.metaKey) return;
    if (isEditableTarget(event.target)) return;
    const key = event.key.toLowerCase();
    const byKey: Record<string, HTMLButtonElement | undefined> = {
      "1": modeButtons.get("read"),
      "2": modeButtons.get("markup"),
      "3": modeButtons.get("review"),
      "4": toolButtons.get("highlight"),
      "5": toolButtons.get("box"),
      "6": toolButtons.get("circle"),
      "7": toolButtons.get("arrow"),
      "8": toolButtons.get("freehand"),
    };
    const target = byKey[key];
    if (target) {
      event.preventDefault();
      target.click();
    }
  });

  // --- panel ---
  panel.classList.add("annot-panel");

  function setMode(next: EditorMode): void {
    controller.setMode(next);
    for (const [mode, b] of modeButtons) b.classList.toggle("active", mode === next);
    toolbar.dataset.mode = next;
    menuBtn.title = next === "markup" ? "PDF markup active" : "PDF tools";

    panel.dataset.mode = next;
  }

  function setCategory(next: AnnotationCategory): void {
    controller.setCategory(next);
    for (const [category, b] of catButtons)
      b.classList.toggle("active", category === next);
  }

  function setTool(next: AnnotationTool): void {
    controller.setTool(next);
    for (const [tool, b] of toolButtons) b.classList.toggle("active", tool === next);
  }

  function clearAll(): void {
    const items = controller.annotations().filter(isOwn);
    if (items.length === 0) return;
    const ok = globalThis.confirm?.(
      commentText("deleteOwn"),
    );
    if (ok === false) return;
    for (const annotation of [...items]) controller.removeAnnotation(annotation.id);
    renderPanel();
  }

  function exportMarkdown(): void {
    const md = controller.exportMarkdown();
    const blob = new Blob([md], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "review-comments.md";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    exported = true;
  }

  /** Without a name it was drawn in this window. */
  function isOwn(annotation: Annotation): boolean {
    return annotation.me !== false;
  }

  function sayWhereKept(): void {
    line.textContent = commentText(controller.keepsComments ? keeping : "here");
    const trouble = controller.keepsComments && ["failed", "refused"].includes(keeping);
    line.classList.toggle("annot-not-saved", trouble);
  }

  function renderPanel(focusId?: string): void {
    const items = controller.annotations();
    panel.replaceChildren();
    // Visibility is content-based (hidden only when empty), NOT mode-based — so
    // comments (and their delete buttons) stay reachable in every mode. Losing
    // access to your own marks when switching to Read was the reported trap.
    panel.classList.toggle("annot-panel--empty", items.length === 0);
    if (items.length === 0) {
      const empty = document.createElement("p");
      empty.className = "annot-empty";
      empty.textContent =
        commentText("empty");
      panel.appendChild(empty);
      return;
    }
    sayWhereKept();
    panel.appendChild(line);
    for (const annotation of items) {
      panel.appendChild(renderRow(annotation, annotation.id === focusId));
    }
  }

  /**
   * Nobody loses the place in a box because somebody else wrote something, and
   * nobody waits for an answer because the cursor still stands in the question.
   */
  function renderAround(inUse: HTMLElement): void {
    const items = controller.annotations();
    const at = items.findIndex(({ id }) => id === inUse.dataset.id);
    if (at < 0) return; // deleted by somebody else: the words stay until the box is left
    for (const row of panel.querySelectorAll(".annot-row")) if (row !== inUse) row.remove();
    inUse.before(...items.slice(0, at).map((one) => renderRow(one, false)));
    inUse.after(...items.slice(at + 1).map((one) => renderRow(one, false)));
    inUse.dataset.status = items[at].status;
    for (const answer of inUse.querySelectorAll(".annot-answer")) answer.remove();
    inUse.querySelector(".annot-row-body")?.after(...(items[at].answers ?? []).map(answerRow));
    sayWhereKept();
  }

  /** A button; then a box that stays, with its words, however often the list is drawn. */
  function replyBox(id: string): HTMLElement {
    const box = document.createElement("div");
    box.className = "annot-reply";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-sm";
    if (!answering.has(id)) {
      button.classList.add("annot-answer-it");
      button.textContent = commentText("answer");
      button.addEventListener("click", () => {
        answering.set(id, "");
        const open = replyBox(id);
        box.replaceWith(open);
        open.querySelector("textarea")?.focus();
      });
      box.append(button);
      return box;
    }
    const words = document.createElement("textarea");
    words.rows = 2;
    words.placeholder = commentText("answerHere");
    words.setAttribute("aria-label", commentText("answer"));
    words.value = answering.get(id) ?? "";
    button.textContent = commentText("send");
    const look = (): void => {
      answering.set(id, words.value);
      button.disabled = !words.value.trim();
    };
    const send = (): void => {
      if (button.disabled) return;
      answering.delete(id);
      controller.answerAnnotation?.(id, words.value);
      renderPanel();
    };
    look();
    words.addEventListener("input", look);
    words.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && (event.ctrlKey || event.metaKey) && !event.isComposing) send();
      // Opened by mistake: nothing in it, nothing lost.
      if (event.key === "Escape" && !words.value.trim()) {
        answering.delete(id);
        renderPanel();
      }
    });
    button.addEventListener("click", send);
    box.append(words, button);
    return box;
  }

  function renderRow(annotation: Annotation, focus: boolean): HTMLElement {
    const row = document.createElement("div");
    row.className = "annot-row";
    row.dataset.id = annotation.id;
    row.dataset.category = annotation.category;
    row.dataset.status = annotation.status;
    const own = isOwn(annotation);
    // Right-click quick menu (operator request): change category or delete
    // without hunting for the trash icon.
    row.addEventListener("contextmenu", (event) => {
      if (!own) return;
      event.preventDefault();
      const items: ContextMenuItem[] = [
        ...ANNOTATION_CATEGORIES.filter((c) => c !== annotation.category).map(
          (category) => ({
            label: labelText(CATEGORY_LABELS[category]),
            icon: CATEGORY_ICONS[category],
            onSelect: () => {
              controller.setAnnotationCategory(annotation.id, category);
              renderPanel();
            },
          }),
        ),
        { separator: true },
        {
          label: labelText("Delete comment"),
          icon: "fa-trash",
          danger: true,
          onSelect: () => {
            controller.removeAnnotation(annotation.id);
            renderPanel();
          },
        },
      ];
      showContextMenu(event.clientX, event.clientY, items);
    });

    const head = document.createElement("div");
    head.className = "annot-row-head";
    const badge = document.createElement("span");
    badge.className = "annot-badge";
    badge.innerHTML = `<i class="fas ${CATEGORY_ICONS[annotation.category]}"></i> ${
      labelText(CATEGORY_LABELS[annotation.category])
    }`;
    const page = document.createElement("button");
    page.type = "button";
    page.className = "annot-page";
    page.textContent = `p.${annotation.page}`;
    page.title = commentText("toPage");
    page.addEventListener("click", () => controller.goToPage?.(annotation.page));
    const del = iconButton("fa-trash", labelText("Delete comment"));
    del.classList.add("annot-del");
    del.addEventListener("click", () => {
      controller.removeAnnotation(annotation.id);
      renderPanel();
    });
    head.append(badge, page);
    if (annotation.name) {
      const who = document.createElement("span");
      who.className = "annot-who";
      who.textContent = nameOf(annotation.name, annotation.agent);
      head.append(who);
    }
    if (controller.keepsComments && controller.setAnnotationStatus) {
      const isDone = annotation.status === "addressed";
      const done = iconButton(isDone ? "fa-rotate-left" : "fa-check", commentText(isDone ? "open" : "done"));
      done.classList.add("annot-done");
      done.addEventListener("click", () => {
        controller.setAnnotationStatus?.(annotation.id, isDone ? "open" : "addressed");
        renderPanel();
      });
      head.append(done);
    }
    if (own) head.append(del);

    const body = document.createElement("div");
    body.className = "annot-row-body";
    row.append(head);
    if (annotation.earlier) {
      const note = document.createElement("p");
      note.className = "annot-earlier";
      note.textContent = commentText("earlier");
      row.append(note);
    }
    row.append(body, ...(annotation.answers ?? []).map(answerRow));
    if (controller.keepsComments && controller.answerAnnotation) row.append(replyBox(annotation.id));
    if (controller.keepsComments && opts.onPropose) {
      const propose = document.createElement("button");
      propose.type = "button";
      propose.className = "btn btn-sm";
      propose.textContent = labelText("Propose a paragraph change");
      const note = document.createElement("small");
      note.setAttribute("role", "status");
      propose.addEventListener("click", () => {
        note.textContent = opts.onPropose?.(annotation.id)
          ? ""
          : labelText("Save the comment before proposing a change.");
      });
      row.append(propose, note);
    }
    if (!own) {
      const words = document.createElement("p");
      words.className = "annot-words";
      words.textContent = annotation.text;
      body.appendChild(words);
      return row;
    }
    const textarea = document.createElement("textarea");
    textarea.className = "annot-text";
    textarea.rows = 2;
    textarea.placeholder = commentText("placeholder");
    textarea.value = annotation.text;
    textarea.addEventListener("input", () => {
      exported = false;
      controller.setAnnotationText(annotation.id, textarea.value);
    });
    body.appendChild(textarea);
    if (focus) {
      queueMicrotask(() => textarea.focus());
    }
    return row;
  }

  setMode("read");
  setCategory("highlight");
  setTool("highlight");
  renderPanel();

  return {
    onAnnotate(annotation) {
      exported = false;
      renderPanel(annotation.id);
    },
    refresh() {
      const inUse = panel.contains(document.activeElement)
        ? document.activeElement?.closest<HTMLElement>(".annot-row")
        : null;
      if (inUse) renderAround(inUse);
      else renderPanel();
    },
    setKeeping(state) {
      keeping = state;
      sayWhereKept();
    },
  };
}
