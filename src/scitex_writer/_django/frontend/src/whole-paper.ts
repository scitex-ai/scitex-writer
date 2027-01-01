/**
 * The whole paper is chosen where a section is chosen: its sections stand in
 * place of the text, each a way to its own.
 */

import { controlsTranslate } from "./controls-i18n";

export interface WholeRow {
  name: string;
  length: string;
  open: () => void;
}

export class WholePaper {
  private readonly box = document.createElement("div");

  constructor(private readonly editor: HTMLElement) {
    this.box.className = "whole-paper";
    this.box.hidden = true;
    editor.append(this.box);
  }

  show(title: string, rows: WholeRow[]): void {
    const head = document.createElement("h3");
    head.textContent = title;
    const say = document.createElement("p");
    say.textContent = controlsTranslate("chooseToWrite");
    this.box.replaceChildren(head, say, ...rows.map(rowOf));
    this.setOpen(true);
  }

  hide(): void {
    this.setOpen(false);
  }

  /** The covered text takes no key while it cannot be seen. */
  private setOpen(open: boolean): void {
    this.box.hidden = !open;
    for (const one of this.editor.children) {
      if (one !== this.box) (one as HTMLElement).inert = open;
    }
  }
}

function rowOf({ name, length, open }: WholeRow): HTMLElement {
  const row = document.createElement("button");
  row.type = "button";
  row.className = "whole-paper-row";
  const words = document.createElement("span");
  words.textContent = name;
  const long = document.createElement("small");
  long.textContent = length;
  row.append(words, long);
  row.addEventListener("click", open);
  return row;
}
