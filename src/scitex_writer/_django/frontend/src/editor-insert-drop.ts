/**
 * Drop a cite/ref card into Monaco at the drop position (split out of index.ts).
 */

import type { MonacoEditor } from "@scitex/sdk/ui/monaco-editor";
import { CITE_MIME, FIGURE_MIME, INSERT_MIME } from "./insert-panel";

interface FigureDrop {
  /** Puts a figure of the project into the paper; its reference, or null. */
  add(path: string): Promise<string | null>;
  onReadOnly(): void;
}

/** Only our own kinds are taken, so any other text dropped here goes its usual way. */
export function wireInsertDrop(
  host: HTMLElement,
  editor: MonacoEditor,
  figure: FigureDrop,
): void {
  const kindOf = (event: DragEvent): string | undefined =>
    [INSERT_MIME, CITE_MIME, FIGURE_MIME].find((mime) => event.dataTransfer?.types.includes(mime));

  host.addEventListener("dragover", (event) => {
    if (!kindOf(event)) return;
    event.preventDefault();
    event.dataTransfer!.dropEffect = "copy";
  });
  host.addEventListener("drop", (event) => {
    const kind = kindOf(event);
    const payload = kind && event.dataTransfer!.getData(kind);
    if (!payload) return;
    const isFigure = kind === FIGURE_MIME;
    if (!isFigure && !(payload.startsWith("\\cite") || payload.startsWith("\\ref"))) return;
    event.preventDefault();
    const mEditor = editor.getEditor();
    if (!mEditor) return;
    const target = mEditor.getTargetAtClientPoint?.(event.clientX, event.clientY);
    const position = target?.position || mEditor.getPosition();
    if (!position) return;
    const put = (text: string): boolean => {
      const { lineNumber, column } = position;
      const range = {
        startLineNumber: lineNumber,
        endLineNumber: lineNumber,
        startColumn: column,
        endColumn: column,
      };
      const done = mEditor.executeEdits("cite-drop", [{ range, text, forceMoveMarkers: true }]);
      mEditor.focus();
      return done !== false;
    };
    if (!isFigure) {
      put(payload);
      return;
    }
    const model = mEditor.getModel();
    void figure.add(payload).then((reference) => {
      // Another section may be open by now: its text is not the one dropped on.
      if (reference && (mEditor.getModel() !== model || !put(reference))) figure.onReadOnly();
    });
  });
}
