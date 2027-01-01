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
  /** `both`: theirs stays, and the own side is saved beside it. */
  choice: "back" | "save" | "both";
}

/** When each text was written last, in milliseconds; not known for every one. */
export interface WrittenAt {
  theirs?: number;
  mine?: number;
  /** The left side is the text on the screen, the right one has kept words in it. */
  missed?: boolean;
}

export function compareTexts(
  editor: MonacoEditor,
  theirs: string,
  mine: string,
  at: WrittenAt = {},
  /** At each change of the own side: the window may never be closed. */
  onTyped: (mine: string) => void = () => undefined,
): Promise<Compared> {
  const monaco = editor.getMonaco();
  const dialog = document.createElement("dialog");
  dialog.className = "compare-texts";
  dialog.setAttribute("aria-label", text("compareTitle"));
  const head = document.createElement("div");
  head.className = "compare-texts-head";
  const names = document.createElement("div");
  names.className = "compare-texts-names";
  names.append(
    named(at.missed ? "textNow" : "theirs", "savedAt", at.theirs),
    named(at.missed ? "withMissed" : "mine", "writtenAt", at.mine),
  );
  head.append(label("compareTitle", "h3"), label(at.missed ? "missedLegend" : "legend", "p"), names);
  const host = document.createElement("div");
  host.className = "compare-texts-editor";
  const actions = document.createElement("div");
  actions.className = "compare-texts-actions";
  const back = button("back", "btn");
  const save = button("saveThis", "btn");
  const both = button("keepBoth", "btn btn-primary");
  back.style.flexShrink = "0"; // one word: not on two lines
  actions.append(both, save, back);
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
  const updateSave = () => {
    save.disabled = Boolean(
      at.missed && modified.getValue() === original.getValue(),
    );
  };
  updateSave();
  modified.onDidChangeContent(() => {
    updateSave();
    onTyped(modified.getValue());
  });
  diff.revealFirstDiff(); // in a long section it may be far below
  both.focus(); // nothing is lost by the choice that is made already

  return new Promise((resolve) => {
    const finish = (choice: Compared["choice"]) => {
      const result = { mine: modified.getValue(), choice };
      diff.setModel(null); // it may still be comparing them
      diff.dispose();
      original.dispose();
      modified.dispose();
      dialog.close();
      dialog.remove();
      resolve(result);
    };
    back.addEventListener("click", () => finish("back"));
    save.addEventListener("click", () => finish("save"));
    both.addEventListener("click", () => finish("both"));
    dialog.addEventListener("cancel", (event) => {
      event.preventDefault();
      finish("back");
    });
  });
}

type Word = Parameters<typeof text>[0];

function label(word: Word, tag = "span"): HTMLElement {
  const element = document.createElement(tag);
  element.textContent = text(word);
  return element;
}

/** Whose text it is, and when it was written. */
function named(word: Word, when: Word, at?: number): HTMLElement {
  const element = label(word);
  if (!at) return element;
  const time = document.createElement("time");
  const then = new Date(at);
  time.dateTime = then.toISOString();
  const shown = then.toLocaleString(document.documentElement.lang || undefined, {
    year: then.getFullYear() === new Date().getFullYear() ? undefined : "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  time.textContent = text(when, { time: shown });
  element.append(time);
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
