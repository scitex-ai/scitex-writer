/**
 * Fields for the title and the authors, in place of their TeX files. What is
 * typed goes into the editor's text, so it is saved, compared and kept exactly
 * like any other section.
 */

import type { MonacoEditor } from "@scitex/sdk/ui/monaco-editor";
import {
  type Author,
  type Authors,
  readAuthors,
  readTitle,
  writeAuthors,
  writeTitle,
} from "./front-matter";
import { frontMatterText as text } from "./front-matter-i18n";
import { originalPath } from "./paper-language";

type Kind = "title" | "authors";

function kindOf(path: string | null): Kind | null {
  const original = path && originalPath(path);
  if (original === "00_shared/title.tex") return "title";
  return original === "00_shared/authors.tex" ? "authors" : null;
}

function make<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className: string,
  words = "",
): HTMLElementTagNameMap[K] {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = words;
  return element;
}

export class FrontMatterForm {
  private readonly form = make("div", "front-matter-form");
  private readonly toggle = make("button", "btn btn-sm front-matter-toggle");
  private kind: Kind | null = null;
  private asLatex = false;
  private writing = false;

  constructor(
    private readonly editor: MonacoEditor,
    /** The element of the text editor, hidden while the fields are shown. */
    private readonly host: HTMLElement,
  ) {
    this.toggle.type = "button";
    this.toggle.addEventListener("click", () => {
      this.asLatex = !this.asLatex;
      this.render();
    });
    host.before(this.toggle, this.form);
    editor.getEditor()?.onDidChangeModelContent(() => {
      // Somebody else's newer text, or an undo: show it in the fields.
      if (this.kind && !this.writing) this.render();
    });
    editor.getEditor()?.onDidChangeConfiguration(() => this.lock());
    this.render();
  }

  /** The section `path` is open now (null: none). */
  opened(path: string | null): void {
    this.kind = kindOf(path);
    this.asLatex = false;
    this.render();
  }

  private render(): void {
    const value = this.kind ? this.editor.getValue() : "";
    const title = this.kind === "title" ? readTitle(value) : null;
    const authors = this.kind === "authors" ? readAuthors(value) : null;
    const readable = title !== null || authors !== null;
    const shown = readable && !this.asLatex;
    const changed = this.toggle.hidden === readable || this.form.hidden === shown;
    this.toggle.hidden = !readable;
    this.toggle.textContent = text(this.asLatex ? "asFields" : "asLatex");
    this.form.hidden = !shown;
    this.host.classList.toggle("u-hidden", shown);
    if (!shown) {
      this.form.replaceChildren();
      // Measuring the page is slow: only when something came or went.
      if (changed) this.editor.getEditor()?.layout();
      return;
    }
    if (title !== null) this.showTitle(title);
    else if (authors) this.showAuthors(authors);
    this.lock();
  }

  /** While the text cannot be changed, a field would take words and lose them. */
  private lock(): void {
    const locked = this.editor.getEditor()?.getRawOptions().readOnly === true;
    for (const control of this.form.querySelectorAll<HTMLInputElement>("input, textarea, button"))
      control.disabled = locked;
  }

  private write(change: (value: string) => string): void {
    const monaco = this.editor.getEditor();
    const model = monaco?.getModel();
    if (!monaco || !model) return;
    const next = change(this.editor.getValue());
    if (next === this.editor.getValue()) return;
    this.writing = true;
    try {
      monaco.pushUndoStop();
      monaco.executeEdits("front-matter", [{ range: model.getFullModelRange(), text: next }]);
    } finally {
      this.writing = false;
    }
  }

  private field(
    label: string,
    value: string,
    lines: number,
    onInput: (value: string) => void,
  ): HTMLLabelElement {
    const wrapper = make("label", "front-matter-field");
    const input = lines
      ? make("textarea", "front-matter-input")
      : make("input", "front-matter-input");
    if (input instanceof HTMLTextAreaElement) input.rows = lines;
    input.value = value;
    input.addEventListener("input", () => onInput(input.value));
    wrapper.append(make("span", "front-matter-label", label), input);
    return wrapper;
  }

  private showTitle(title: string): void {
    const field = this.field(text("title"), title, 3, (value) =>
      this.write((tex) => writeTitle(tex, value)),
    );
    const input = field.querySelector("textarea");
    if (input) input.placeholder = text("titleExample");
    this.form.replaceChildren(field, make("p", "front-matter-hint", text("titleHint")));
  }

  private showAuthors(value: Authors): void {
    const save = () => this.write((tex) => writeAuthors(tex, value));
    /** After a change of the rows themselves. */
    const again = () => {
      save();
      this.showAuthors(value);
    };
    const email = this.field(text("email"), value.email, 0, (address) => {
      value.email = address;
      save();
    });
    email.hidden = !value.authors.some((author) => author.corresponding);
    const add = make("button", "btn btn-secondary", text("add"));
    add.type = "button";
    add.addEventListener("click", () => {
      value.authors.push({ name: "", affiliations: [], corresponding: false });
      again();
      this.form.querySelector<HTMLInputElement>(
        ".front-matter-author:last-of-type input",
      )?.focus();
    });
    this.form.replaceChildren(
      make("h3", "front-matter-heading", text("authors")),
      make("p", "front-matter-hint", text("authorsHint")),
      ...value.authors.map((author, index) => this.row(value, author, index, save, again)),
      add,
      email,
    );
  }

  private row(
    value: Authors,
    author: Author,
    index: number,
    save: () => void,
    again: () => void,
  ): HTMLElement {
    const row = make("fieldset", "front-matter-author");
    const buttons = make("div", "front-matter-buttons");
    const button = (label: string, action: () => void) => {
      const element = make("button", "btn btn-sm btn-secondary", label);
      element.type = "button";
      element.addEventListener("click", () => {
        action();
        again();
      });
      buttons.append(element);
    };
    if (index > 0)
      button(text("up"), () => {
        value.authors.splice(index - 1, 0, ...value.authors.splice(index, 1));
      });
    if (value.authors.length > 1) button(text("remove"), () => value.authors.splice(index, 1));
    const check = make("label", "front-matter-check");
    const box = make("input", "");
    box.type = "checkbox";
    box.checked = author.corresponding;
    box.addEventListener("change", () => {
      for (const other of value.authors) other.corresponding = false;
      author.corresponding = box.checked;
      again();
    });
    check.append(box, make("span", "", text("corresponding")));
    row.append(
      make("legend", "front-matter-legend", text("author", index + 1)),
      this.field(text("name"), author.name, 0, (name) => {
        author.name = name;
        save();
      }),
      this.field(text("affiliation"), author.affiliations.join("\n"), 2, (places) => {
        author.affiliations = places.split("\n").map((place) => place.trim()).filter(Boolean);
        save();
      }),
      make("p", "front-matter-hint", text("affiliationHint")),
      check,
      buttons,
    );
    return row;
  }
}
