/**
 * "Import paper": a researcher with a finished LaTeX paper brings its ZIP.
 *
 * The server reads the ZIP and says what it found and what it would replace;
 * nothing is written before the person agrees to exactly that.
 */

import { HttpError, importPaper, type PaperImport } from "./api";
import type { ImportExportEntry } from "./import-export";
import { importPaperText as t, serverSentence } from "./import-paper-i18n";

export interface ImportPaperDeps {
  /** Save what is typed. False: a save was refused, and the page says so. */
  beforeImport(): Promise<boolean>;
  /** The project's files are different now, or (`done` false) as before. */
  afterImport(done: boolean): Promise<void>;
  makePdf(): void;
}

function element<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className = "",
  text = "",
): HTMLElementTagNameMap[K] {
  const made = document.createElement(tag);
  if (className) made.className = className;
  if (text) made.textContent = text;
  return made;
}

function button(text: string, primary: boolean, onClick: () => void): HTMLButtonElement {
  const made = element("button", `btn ${primary ? "btn-primary" : "btn-secondary"}`, text);
  made.type = "button";
  made.addEventListener("click", onClick);
  return made;
}

function list(items: string[], className: string): HTMLUListElement {
  const made = element("ul", className);
  made.append(...items.map((item) => element("li", "", item)));
  return made;
}

export class ImportPaper {
  private readonly dialog = element("dialog", "import-paper");
  private readonly body = element("div", "import-paper-body");
  private readonly actions = element("div", "import-paper-actions");
  private readonly input = element("input");
  private busy = false;

  constructor(private readonly deps: ImportPaperDeps) {
    this.dialog.setAttribute("aria-label", t("heading"));
    this.body.setAttribute("aria-live", "polite");
    this.input.type = "file";
    this.input.accept = ".zip,application/zip";
    this.input.hidden = true;
    this.input.addEventListener("change", () => {
      const zip = this.input.files?.[0];
      this.input.value = ""; // the same file can be chosen again
      if (zip) void this.read(zip);
    });
    this.dialog.addEventListener("cancel", (event) => {
      if (this.busy) event.preventDefault();
    });
    this.dialog.append(
      element("h3", "import-paper-heading", t("heading")),
      this.body,
      this.actions,
      this.input,
    );
    document.body.append(this.dialog);
  }

  open(): void {
    this.start();
    this.dialog.showModal();
  }

  private start(error = ""): void {
    this.busy = false;
    const lines = [element("p", "", t("intro"))];
    if (error) {
      const said = element("p", "import-paper-error", error);
      said.setAttribute("role", "alert");
      lines.unshift(said);
    }
    this.show(lines, [
      button(t("cancel"), false, () => this.dialog.close()),
      button(t("choose"), true, () => this.input.click()),
    ]);
  }

  private wait(text: string): void {
    this.busy = true;
    this.show([element("p", "", text)], []);
  }

  private show(body: HTMLElement[], actions: HTMLElement[]): void {
    this.body.replaceChildren(...body);
    this.actions.replaceChildren(...actions);
  }

  private async read(zip: File): Promise<void> {
    this.wait(t("reading"));
    // First, so the answer is about the text as it is on the screen.
    if (!(await this.deps.beforeImport())) {
      this.busy = false;
      this.dialog.close();
      return;
    }
    try {
      this.ask(zip, await importPaper(zip));
    } catch (error) {
      this.start(said(error));
    } finally {
      await this.deps.afterImport(false);
    }
  }

  private ask(zip: File, paper: PaperImport): void {
    this.busy = false;
    const gone = [...paper.replaced, ...paper.taken_out];
    const lines: HTMLElement[] = [
      element("p", "import-paper-name", t("found", { name: zip.name })),
      foundTable(paper),
    ];
    if (gone.length) {
      lines.push(
        element("p", "import-paper-warning", t("replaces", { n: String(gone.length) })),
        list(gone, "import-paper-files"),
        element("p", "", t("copyKept")),
      );
    } else {
      lines.push(element("p", "", t("replacesNothing")));
    }
    lines.push(...notes(paper));
    this.show(lines, [
      button(t("cancel"), false, () => this.dialog.close()),
      button(t("chooseOther"), false, () => this.input.click()),
      button(t(gone.length ? "confirmReplace" : "confirm"), true, () => {
        void this.bringIn(zip, paper.version);
      }),
    ]);
  }

  private async bringIn(zip: File, version: string): Promise<void> {
    this.wait(t("importing"));
    if (!(await this.deps.beforeImport())) {
      this.busy = false;
      this.dialog.close();
      return;
    }
    let paper: PaperImport;
    try {
      paper = await importPaper(zip, version);
    } catch (error) {
      this.start(said(error));
      await this.deps.afterImport(false);
      return;
    }
    await this.deps.afterImport(true);
    this.busy = false;
    const lines = [element("p", "import-paper-name", t("done"))];
    if (paper.kept_in) {
      lines.push(element("p", "import-paper-place", t("kept", { place: paper.kept_in })));
    }
    this.show(
      [...lines, ...notes(paper)],
      [
        button(t("close"), false, () => this.dialog.close()),
        button(t("makePdf"), true, () => {
          this.dialog.close();
          this.deps.makePdf();
        }),
      ],
    );
  }
}

/** The way in from the side panel; its button opens the same dialog. */
export function importPaperEntry(): ImportExportEntry {
  return {
    title: t("heading"),
    icon: "fa-file-import",
    render: () => `
      <p class="details-hint">${t("intro")}</p>
      <button type="button" class="btn btn-secondary" data-import-paper>${t("button")}</button>`,
  };
}

function foundTable(paper: PaperImport): HTMLElement {
  const rows: [string, string][] = [
    [t("title"), paper.title],
    [t("authors"), paper.authors.join(", ")],
    [t("abstract"), paper.abstract ? t("yes") : ""],
    [t("sections"), paper.sections.join(", ")],
    [t("references"), paper.references.join(", ")],
    [t("files"), paper.files.join(", ")],
  ];
  const table = element("dl", "import-paper-found");
  for (const [name, value] of rows) {
    table.append(element("dt", "", name), element("dd", value ? "" : "is-missing", value || t("none")));
  }
  return table;
}

function notes(paper: PaperImport): HTMLElement[] {
  if (!paper.notes.length) return [];
  const sentences = paper.notes.map((note) =>
    serverSentence(note.code, note.text, { names: note.names, place: note.place }),
  );
  return [element("p", "import-paper-name", t("notes")), list(sentences, "import-paper-notes")];
}

/** What the server says is wrong, or that it did not work. */
function said(error: unknown): string {
  if (error instanceof HttpError) {
    const { code, error: english, values } = error.body;
    if (typeof code === "string" && typeof english === "string") {
      return serverSentence(code, english, (values ?? {}) as Record<string, string>);
    }
  }
  console.error("[import-paper]", error);
  return t("failed");
}
