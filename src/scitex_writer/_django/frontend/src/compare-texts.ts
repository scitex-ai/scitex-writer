/**
 * Theirs and mine side by side (one below the other on a phone). The own side
 * can be changed, so the person puts the two together here and saves.
 */

import type { MonacoEditor } from "@scitex/sdk/ui/monaco-editor";
import { changedFileText as text } from "./changed-file-i18n";
import "./monaco-diff";

const NARROW_PX = 768;

export interface Compared {
  /** The own side as it is when the window closes. */
  mine: string;
  save: boolean;
}

export function compareTexts(
  editor: MonacoEditor,
  theirs: string,
  mine: string,
): Promise<Compared> {
  const monaco = editor.getMonaco();
  const dialog = document.createElement("dialog");
  dialog.className = "compare-texts";
  dialog.setAttribute("aria-label", text("compareTitle"));
  const head = document.createElement("div");
  head.className = "compare-texts-head";
  const names = document.createElement("div");
  names.className = "compare-texts-names";
  names.append(label("theirs"), label("mine"));
  head.append(label("compareTitle", "h3"), label("legend", "p"), names);
  const host = document.createElement("div");
  host.className = "compare-texts-editor";
  const actions = document.createElement("div");
  actions.className = "compare-texts-actions";
  const back = button("back", "btn");
  const save = button("saveThis", "btn btn-primary");
  actions.append(back, save);
  dialog.append(head, host, actions);
  // Inside the app, whose colours it uses.
  (document.querySelector(".writer-app") ?? document.body).appendChild(dialog);
  dialog.showModal();

  // Not the SDK's diff component: each one adds a theme observer that never
  // goes away and would overrule the Writer's own theme.
  const diff = monaco.editor.createDiffEditor(host, {
    automaticLayout: true,
    renderSideBySide: window.innerWidth > NARROW_PX,
    useInlineViewWhenSpaceIsLimited: false,
    originalEditable: false,
    readOnly: false,
    wordWrap: "on",
    diffWordWrap: "on",
    ignoreTrimWhitespace: false,
    minimap: { enabled: false },
    scrollBeyondLastLine: false,
    renderOverviewRuler: false,
    fontSize: 14,
  });
  const original = monaco.editor.createModel(theirs, "latex");
  const modified = monaco.editor.createModel(mine, "latex");
  diff.setModel({ original, modified });
  diff.getModifiedEditor().focus();

  return new Promise((resolve) => {
    const finish = (saved: boolean) => {
      const result = { mine: modified.getValue(), save: saved };
      diff.dispose();
      original.dispose();
      modified.dispose();
      dialog.close();
      dialog.remove();
      resolve(result);
    };
    back.addEventListener("click", () => finish(false));
    save.addEventListener("click", () => finish(true));
    dialog.addEventListener("cancel", (event) => {
      event.preventDefault();
      finish(false);
    });
  });
}

type Word = Parameters<typeof text>[0];

function label(word: Word, tag = "span"): HTMLElement {
  const element = document.createElement(tag);
  element.textContent = text(word);
  return element;
}

function button(word: Word, className: string): HTMLButtonElement {
  const element = document.createElement("button");
  element.type = "button";
  element.className = className;
  element.dataset.choice = word;
  element.textContent = text(word);
  return element;
}
