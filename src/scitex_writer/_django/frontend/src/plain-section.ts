/**
 * A section as plain text: the LaTeX lines around it are hidden, not removed.
 * The editor still holds the whole file, so saving, the check for somebody
 * else\x27s change and undo work as for every other file.
 */

import type { MonacoEditor } from "@scitex/sdk/ui/monaco-editor";
import { frontMatterText as text } from "./front-matter-i18n";
import { type OwnLines, ownLines } from "./own-lines";

export class PlainSection {
  private readonly toggle = document.createElement("button");
  private readonly sample = document.createElement("p");
  /** Tells the hidden lines apart from those the editor folds. */
  private readonly source = {};
  private open = false;
  private asLatex = false;
  private isSample = false;

  constructor(
    private readonly editor: MonacoEditor,
    before: HTMLElement,
  ) {
    this.toggle.type = "button";
    this.toggle.className = "btn btn-sm front-matter-toggle";
    this.toggle.addEventListener("click", () => {
      this.asLatex = !this.asLatex;
      this.render();
    });
    this.sample.className = "section-sample";
    this.sample.setAttribute("role", "status");
    this.sample.textContent = text("sample");
    before.before(this.toggle, this.sample);
    editor.getEditor()?.onDidChangeModelContent(() => {
      this.isSample = false;
      this.render();
    });
    this.render();
  }

  /** Another file is open now. */
  opened(): void {
    this.open = true;
    this.asLatex = false;
    this.isSample = false;
    const lines = this.render();
    if (lines) this.editor.getEditor()?.setPosition({ lineNumber: lines.first, column: 1 });
  }

  /** The open text is still the one of the template. */
  markSample(): void {
    this.isSample = true;
    this.render();
  }

  /** The writer\x27s own lines, or null when the whole file is shown. */
  get shown(): OwnLines | null {
    return this.open && !this.asLatex ? ownLines(this.editor.getValue()) : null;
  }

  /** Shows the whole file when `line` is one of the hidden ones. */
  reveal(line: number): void {
    const lines = this.shown;
    if (!lines || (line >= lines.first && line <= lines.last)) return;
    this.asLatex = true;
    this.render();
  }

  private words(lines: OwnLines): string {
    const all = this.editor.getValue().split(/\r?\n/);
    return all.slice(lines.first - 1, lines.last).join("\n");
  }

  private render(): OwnLines | null {
    const own = this.open ? ownLines(this.editor.getValue()) : null;
    const lines = this.asLatex ? null : own;
    this.toggle.hidden = !own;
    this.toggle.textContent = text(this.asLatex ? "asText" : "asLatex");
    this.sample.hidden = !this.isSample || !lines || !this.words(lines).trim();
    const monaco = this.editor.getEditor();
    const model = monaco?.getModel();
    if (!monaco || !model) return lines;
    const hidden = [];
    const end = model.getLineCount();
    const range = (from: number, to: number) => ({
      startLineNumber: from, startColumn: 1, endLineNumber: to, endColumn: 1,
    });
    if (lines && lines.first > 1) hidden.push(range(1, lines.first - 1));
    if (lines && lines.last < end) hidden.push(range(lines.last + 1, end));
    monaco.setHiddenAreas(hidden, this.source);
    monaco.updateOptions({ lineNumbers: lines ? "off" : "on" });
    monaco.layout();
    return lines;
  }
}
